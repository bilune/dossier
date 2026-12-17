require "time"

module Dossier
  # A country's rule pack (ADR 0007): ordered declarative rules that turn a check's captured inputs
  # into an outcome, and the case decision over the check outcomes. Pure: the same inputs, policy
  # and evaluation time give the same result, which is what decision replay relies on.
  class RulePack
    Evaluation = Data.define(:outcome, :reason_code)
    Decision = Data.define(:outcome, :rfi_items, :blockers)

    SEVERITY = %w[pass warn unverified fail].freeze
    ANSWERED = %w[ok not_found].freeze
    SOURCE_UNAVAILABLE = %w[unavailable rate_limited].freeze
    DOCUMENT_PREFIX = "document_".freeze
    MATCHED = "{matched}".freeze

    class InvalidValue < StandardError; end
    class InvalidPack < StandardError; end

    attr_reader :version

    def initialize(rules, rfi)
      @version = rules.fetch("version")
      @checks = rules.fetch("checks")
      @document_rules = rules.fetch("documents").fetch("rules")
      @decision = rules.fetch("decision")
      @rfi = rfi
      validate!
    end

    def check_codes = @checks.keys

    # `inputs` as captured when the check settled: a connector check's task outcomes and facts per
    # capability, or a document check's uploads.
    def evaluate(check_code, inputs)
      if inputs.fetch("kind") == "documents"
        evaluate_documents(inputs.fetch("documents"))
      else
        evaluate_connector(check_code, inputs.fetch("inputs"), inputs.fetch("signals", {}))
      end
    end

    # `checks` maps each check code to its outcome, reason code and captured inputs. A case that
    # would go to review with gaps the applicant can fill asks for them instead, while `rfi_allowed`.
    def decide(checks:, auto_approve:, evaluated_at:, rfi_allowed: false)
      rejected = checks.any? { |_, check| check["outcome"] == "fail" && @decision.fetch("reject_on").include?(check["reason_code"]) }
      return Decision.new("rejected", [], []) if rejected

      blockers = approval_blockers(checks, evaluated_at)
      blockers.unshift("auto_approve_disabled") unless auto_approve
      return Decision.new("approved", [], []) if blockers.empty?

      items = rfi_items(checks)
      Decision.new(rfi_allowed && items.any? ? "pending_rfi" : "needs_review", items, blockers)
    end

    # The item asking the applicant to fix a check that ended on `reason_code`; nil when the
    # applicant cannot fix it.
    def rfi_item(check_code, reason_code)
      entry = @rfi.fetch("items")[reason_code] or return

      document_type = entry["document_type"] || (check_code.delete_prefix(DOCUMENT_PREFIX) if check_code.start_with?(DOCUMENT_PREFIX))
      message = format(entry.fetch("message"), document: @rfi.fetch("documents").fetch(document_type, document_type.to_s))
      { "code" => entry.fetch("code"), "check" => check_code, "document_type" => document_type, "message" => message }
    end

    private

    # A source that did not answer leaves the check unverified whatever the rules say (ADR 0008). A
    # derived check's rules may also match its signals.
    def evaluate_connector(code, inputs, signals)
      failed = inputs.values.find { !ANSWERED.include?(it.fetch("outcome")) }
      return Evaluation.new("unverified", SOURCE_UNAVAILABLE.include?(failed["outcome"]) ? "source_unavailable" : "source_error") if failed

      rules = @checks.fetch(code).fetch("rules")
      validate_numbers!(rules, inputs)
      rule = rules.find { connector_match?(it["when"], inputs, signals) }
      evaluation(rule.fetch("then"))
    rescue InvalidValue
      Evaluation.new("unverified", "source_error")
    end

    def connector_match?(condition, inputs, signals)
      return true if condition.nil?
      return signal_match?(condition, signals) if condition.key?("signal")

      # A capability the check asked nobody about (no subject known) matches nothing.
      input = inputs[condition.fetch("input")] or return false
      return false if condition.key?("outcome") && !Array(condition["outcome"]).include?(input.fetch("outcome"))
      return true unless condition.key?("field")

      values = field_values(input, condition)
      if condition.key?("is") then values == [ condition["is"] ]
      elsif condition.key?("above") then values.any? { it > condition["above"] }
      else values.any?
      end
    end

    # `is` compares the signal with a value; alone, the signal must be present and not empty or false.
    def signal_match?(condition, signals)
      value = signals[condition.fetch("signal")]
      return value == condition["is"] if condition.key?("is")

      ![ nil, false, [], {}, "" ].include?(value)
    end

    # Every value a numeric comparison reads must be an integer, whichever rule ends up deciding, so a
    # malformed operand never hides behind an earlier match.
    def validate_numbers!(rules, inputs)
      rules.each do |rule|
        condition = rule["when"]
        next unless condition&.key?("above")

        input = inputs[condition.fetch("input")] or next
        raise InvalidValue unless field_values(input, condition).all?(Integer)
      end
    end

    def field_values(input, condition)
      facts = input.fetch("facts").select { it.fetch("field") == condition.fetch("field") }
      if condition.key?("ext")
        facts.map { it.fetch("country_ext", {})[condition["ext"]] }.uniq
      else
        facts.map { it["value"] }.uniq
      end
    end

    # Several uploads of a type (DNIs) give the worst of their outcomes.
    def evaluate_documents(documents)
      return document_evaluation(nil) if documents.empty?

      documents.map { document_evaluation(it) }.max_by { SEVERITY.index(it.outcome) }
    end

    def document_evaluation(document)
      @document_rules.each do |rule|
        matched = document_match(rule["when"], document)
        return evaluation(rule.fetch("then"), matched) if matched
      end
    end

    # Truthy when the rule applies; the matching code when the condition names codes.
    def document_match(condition, document)
      return true if condition.nil?
      missing = condition["document"] == "missing"
      return document.nil? && missing if document.nil? || missing
      return document.fetch("status") == condition["document"] if condition.key?("document")

      key, codes = condition.key?("warning") ? [ "warnings", condition["warning"] ] : [ "findings", condition.fetch("finding") ]
      present = document.fetch(key)
      codes == "any" ? present.first : present.find { Array(codes).include?(it) }
    end

    def evaluation((outcome, reason_code), matched = nil)
      Evaluation.new(outcome, reason_code == MATCHED ? matched : reason_code)
    end

    def approval_blockers(checks, evaluated_at)
      rules = @decision.fetch("auto_approve")
      blockers = rules.fetch("require_pass").reject { checks.dig(it, "outcome") == "pass" }.map { "#{it}_not_passed" }
      unless checks.select { |code, _| code.start_with?(DOCUMENT_PREFIX) }.values.all? { it["outcome"] == "pass" }
        blockers << "documents_not_passed"
      end
      blockers << "authoritative_evidence_missing" unless authoritative?(checks, rules.fetch("authoritative"), evaluated_at)
      blockers << "entity_type_not_supported" unless entity_type_supported?(checks, rules.fetch("entity_types"))
      blockers
    end

    # The decisive fact comes from an authoritative source, observed in the window before the
    # evaluation time and above the confidence threshold. The evaluation time is kept to the second,
    # so observations within that second still count.
    def authoritative?(checks, rule, evaluated_at)
      window = (evaluated_at - (rule.fetch("max_age_hours") * 3600))...(evaluated_at + 1)
      facts(checks, rule.fetch("check"), rule.fetch("field")).any? do |fact|
        rule.fetch("sources").include?(fact["source"]) && fact.fetch("confidence").to_f >= rule.fetch("min_confidence") &&
          window.cover?(Time.iso8601(fact.fetch("observed_at")))
      end
    end

    def entity_type_supported?(checks, rule)
      values = facts(checks, rule.fetch("check"), rule.fetch("field")).map { it["value"] }.uniq
      values.size == 1 && rule.fetch("in").include?(values.first)
    end

    def facts(checks, code, field)
      checks.dig(code, "inputs", "inputs")&.values.to_a.flat_map { it.fetch("facts") }.select { it["field"] == field }
    end

    def rfi_items(checks)
      checks.sort.filter_map { |code, check| rfi_item(code, check["reason_code"]) if check["outcome"] != "pass" }
    end

    def validate!
      (@checks.values.map { it.fetch("rules") } + [ @document_rules ]).each do |rules|
        raise InvalidPack, "#{version}: every rule list must end with a rule without conditions" unless rules.last && !rules.last.key?("when")
      end
    end
  end
end
