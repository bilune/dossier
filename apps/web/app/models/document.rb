# An uploaded PDF and what the document pipeline made of it. Single-instance types count only their
# latest upload; every DNI counts, since a case carries one per person.
class Document < ApplicationRecord
  include PublicIdentifiable

  TYPES = %w[constancia_inscripcion_arca estatuto acta_designacion_autoridades registro_acciones poder dni].freeze
  MULTI_INSTANCE_TYPES = %w[dni].freeze
  MAX_BYTES = 20 * 1024 * 1024
  SETTLED = %w[extracted rejected failed].freeze

  self.public_id_prefix = "doc"

  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :submission

  scope :pending, -> { where(status: "pending") }
  scope :without_content, -> { select(column_names - %w[content]) }

  # The documents that count for a type: every upload of a multi-instance type, else the latest.
  def self.current(submission, document_type)
    uploads = without_content.where(submission:, document_type:, superseded_at: nil).order(:created_at, :id)
    MULTI_INSTANCE_TYPES.include?(document_type) ? uploads.to_a : Array(uploads.last)
  end

  def settled? = SETTLED.include?(status)
end
