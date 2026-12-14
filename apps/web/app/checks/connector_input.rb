# What a connector check sees of one input: the task outcome ("invalid_result" when the result broke
# its contract) and the facts it recorded about the check's subject.
ConnectorInput = Data.define(:outcome, :facts) do
  def answered? = %w[ok not_found].include?(outcome)
  def values(field) = facts.select { it.field == field }.map(&:value).uniq
end
