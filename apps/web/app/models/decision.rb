# Append-only record of a case decision (ADR 0007, c4.md §4.4): the rule pack, policy and evaluation
# time it was made with, and every check's inputs and outcome, enough to replay it exactly.
class Decision < ApplicationRecord
  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :submission

  Replay = Data.define(:outcome, :checks) do
    def matches?(decision) = outcome == decision.outcome && checks == decision.checks.transform_values { it.slice("outcome", "reason_code") }
  end

  class ReplayRefused < StandardError; end

  def self.inputs_sha256(checks) = OpenSSL::Digest::SHA256.hexdigest(canonical(checks).to_json)

  # Keys sorted at every level, so equal content always hashes the same.
  def self.canonical(value)
    case value
    when Hash then value.sort.to_h { |key, inner| [ key, canonical(inner) ] }
    when Array then value.map { canonical(it) }
    else value
    end
  end

  def readonly? = persisted?

  # Re-evaluates every check from its recorded inputs and decides again with the recorded policy
  # flag and evaluation time; nothing is read from the live tables.
  def replay
    rule_pack = begin
      Dossier::CountryPack.for(submission.country_code, version: pack_version).rule_pack
    rescue Dossier::CountryPack::VersionMismatch => error
      raise ReplayRefused, error.message
    end
    raise ReplayRefused, "recorded with #{self.rule_pack}, loaded #{rule_pack.version}" unless rule_pack.version == self.rule_pack
    raise ReplayRefused, "recorded inputs changed" unless self.class.inputs_sha256(checks) == inputs_sha256

    incomplete = checks.select { |_, check| check["inputs"].nil? }.keys
    raise ReplayRefused, "no recorded inputs for #{incomplete.join(', ')}" if incomplete.any?

    replayed = checks.to_h do |code, check|
      evaluation = rule_pack.evaluate(code, check.fetch("inputs"))
      [ code, { "outcome" => evaluation.outcome, "reason_code" => evaluation.reason_code } ]
    end
    decided = rule_pack.decide(checks: checks.to_h { |code, check| [ code, check.merge(replayed[code]) ] },
                               auto_approve:, evaluated_at:, rfi_allowed:)
    Replay.new(decided.outcome, replayed)
  end
end
