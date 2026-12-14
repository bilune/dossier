# Informational credit signal from the central bank's debtor registry (argentina.md §1.2): it warns,
# it never fails a case.
module CreditSignal
  DEBTS = "credit.debts".freeze
  REJECTED_CHECKS = "credit.rejected_checks".freeze
  WORST_ACCEPTED_SITUATION = 2

  def self.evaluate(inputs)
    failed = inputs.values_at(DEBTS, REJECTED_CHECKS).find { !it.answered? }
    return CheckEvaluation.source_failure(failed.outcome) if failed
    return CheckEvaluation.warn("credit_situation") if situations(inputs.fetch(DEBTS)).any? { it > WORST_ACCEPTED_SITUATION }
    return CheckEvaluation.warn("rejected_checks_unpaid") if inputs.fetch(REJECTED_CHECKS).values("credit.rejected_checks_unpaid").any?(&:positive?)

    CheckEvaluation.pass
  end

  def self.situations(input)
    input.facts.select { it.field == "credit.status" }.filter_map { it.country_ext["ar.situacion"] }
  end
  private_class_method :situations
end
