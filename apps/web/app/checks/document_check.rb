# Is each document of a type present, readable and free of blocking findings? Several uploads of a
# multi-instance type (DNIs) give the worst of their outcomes.
module DocumentCheck
  BLOCKING_FINDINGS = %w[poder_expired mandate_expired mandate_order barcode_mismatch].freeze
  # Intake warnings about what the file is: another type than declared, or no recognisable type.
  TYPE_WARNINGS = { "type_mismatch" => "fail", "unclassified" => "warn" }.freeze

  def self.evaluate(documents)
    return CheckEvaluation.fail("document_missing") if documents.empty?

    CheckEvaluation.worst(documents.map { evaluate_one(it) })
  end

  def self.evaluate_one(document)
    case document.status
    when "failed" then CheckEvaluation.unverified("extraction_unavailable")
    when "rejected" then CheckEvaluation.fail("document_unreadable")
    else
      warning = document.validation.fetch("warnings").pluck("code").find { TYPE_WARNINGS.key?(it) }
      return CheckEvaluation.new(TYPE_WARNINGS.fetch(warning), "document_#{warning}") if warning

      codes = document.extraction.fetch("findings").pluck("code")
      blocking = codes.find { BLOCKING_FINDINGS.include?(it) }
      return CheckEvaluation.fail(blocking) if blocking

      codes.any? ? CheckEvaluation.warn(codes.first) : CheckEvaluation.pass
    end
  end
  private_class_method :evaluate_one
end
