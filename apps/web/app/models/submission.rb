class Submission < ApplicationRecord
  include PublicIdentifiable

  STATUSES = %w[pending processing needs_review pending_rfi approved rejected].freeze
  TRANSITIONS = {
    "pending" => %w[processing],
    "processing" => %w[needs_review pending_rfi approved rejected],
    "needs_review" => %w[pending_rfi approved rejected],
    "pending_rfi" => %w[processing needs_review],
    "approved" => [],
    "rejected" => []
  }.freeze
  TERMINAL = %w[approved rejected].freeze
  COUNTRY_CODES = %w[ar].freeze
  INTAKE_FIELDS = %w[country_code tax_id external_id policy_id declared_beneficial_owners applicant identity_verification bank_account].freeze
  # Whole-value patterns: the contract's patterns anchor lines, not values.
  DNI = /\A\d{7,8}\z/
  CUIT = /\A\d{11}\z/

  self.public_id_prefix = "sub"

  belongs_to :tenant
  has_many :check_runs, dependent: :restrict_with_exception
  has_many :documents, dependent: :restrict_with_exception
  has_many :rfis, dependent: :restrict_with_exception
  has_many :decisions, dependent: :restrict_with_exception
  has_many :reviews, dependent: :restrict_with_exception

  class IllegalTransition < StandardError; end

  validates :status, inclusion: { in: STATUSES }
  validates :external_id, length: { maximum: 255 }, format: { without: /\u0000/ }
  validate :declared_owners_well_formed
  validate :applicant_evidence_well_formed
  validate :country_code_supported
  validate :tax_id_valid
  validate :policy_known, on: :create

  normalizes :tax_id, with: ->(value) { Dossier::Cuit.normalize(value) }

  after_create { OutboxEvent.record!(self, "submission.created") }

  # Changes the status and records the event in the caller's transaction, so neither commits
  # without the other. The row lock makes the previous status the one actually replaced; a
  # transition to the current status changes nothing and records nothing, and a transition the
  # lifecycle does not allow raises.
  def transition_to!(new_status)
    new_status = new_status.to_s
    with_lock do
      previous_status = status
      next false if previous_status == new_status
      raise IllegalTransition, "#{previous_status} -> #{new_status}" unless TRANSITIONS.fetch(previous_status).include?(new_status)

      update!(status: new_status)
      OutboxEvent.record!(self, "submission.status_updated", previous_status:)
      true
    end
  end

  def terminal? = TERMINAL.include?(status)

  def pinned_pack = Dossier::CountryPack.for(country_code, version: pack_version)

  private

  # A requested policy must exist in the country's deployed pack, and one that auto-approves needs a
  # tenant enabled for it (ADR 0007); the run pins it, or the default. Intake runs under the API
  # role, which cannot read tenants: the tenant here is the one authentication already loaded.
  def policy_known
    return if policy_id.nil? || errors.include?(:country_code)

    policy = Dossier::CountryPack.for(country_code).policy(policy_id)
    errors.add(:policy_id, :auto_approve_not_enabled) if policy.auto_approve && !tenant&.auto_approve_enabled
  rescue Dossier::CountryPack::UnknownPolicy
    errors.add(:policy_id, :unknown_policy)
  end

  def country_code_supported
    if country_code.blank?
      errors.add(:country_code, :required)
    elsif COUNTRY_CODES.exclude?(country_code)
      errors.add(:country_code, :unsupported_country)
    end
  end

  # The contract's pattern anchors lines, not the whole value, and Postgres cannot store a null byte
  # in jsonb, so both are checked on the decoded values.
  def declared_owners_well_formed
    owners = Array(declared_beneficial_owners)
    return if owners.all? { it.is_a?(Hash) && it["dni"].to_s.match?(DNI) && it["name"].to_s.exclude?("\u0000") }

    errors.add(:declared_beneficial_owners, :invalid_owner)
  end

  def applicant_evidence_well_formed
    { applicant: "dni", identity_verification: "dni", bank_account: "titular_cuit" }.each do |attribute, key|
      value = public_send(attribute)
      next if value.nil?

      pattern = key == "dni" ? DNI : CUIT
      valid = value.is_a?(Hash) && value[key].to_s.match?(pattern) && value.values.grep(String).none? { it.include?("\u0000") }
      errors.add(attribute, :invalid_evidence) unless valid
    end
  end

  # Only `ar` is supported, so every tax ID is a CUIT.
  def tax_id_valid
    return errors.add(:tax_id, :required) if tax_id.blank?

    error = Dossier::Cuit.error(tax_id)
    errors.add(:tax_id, error) if error
  end
end
