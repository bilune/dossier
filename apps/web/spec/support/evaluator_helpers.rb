module EvaluatorHelpers
  def input(outcome, facts = {}) = ConnectorInput.new(outcome:, facts: facts.map { |field, value| Fact.new(field:, value:) })

  def evaluation(outcome, reason_code = nil) = CheckEvaluation.new(outcome, reason_code)
end

RSpec.configure { it.include EvaluatorHelpers, file_path: %r{spec/checks/} }
