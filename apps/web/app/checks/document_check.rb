# Is each document of a type present, readable and free of blocking findings? Several uploads of a
# multi-instance type (DNIs) give the worst of their outcomes.
module DocumentCheck
  BLOCKING_FINDINGS = %w[poder_expired mandate_expired mandate_order barcode_mismatch].freeze

  def self.evaluate(documents)
    return CheckEvaluation.fail("document_missing") if documents.empty?

    CheckEvaluation.worst(documents.map { evaluate_one(it) })
  end

  def self.evaluate_one(document)
    case document.status
    when "failed" then CheckEvaluation.unverified("extraction_unavailable")
    when "rejected" then CheckEvaluation.fail("document_unreadable")
    else
      warnings = document.validation.fetch("warnings").pluck("code")
      return CheckEvaluation.fail("document_type_mismatch") if warnings.include?("type_mismatch")

      codes = document.extraction.fetch("findings").pluck("code")
      blocking = codes.find { BLOCKING_FINDINGS.include?(it) }
      return CheckEvaluation.fail(blocking) if blocking
      return CheckEvaluation.warn("document_unclassified") if warnings.include?("unclassified")

      codes.any? ? CheckEvaluation.warn(codes.first) : CheckEvaluation.pass
    end
  end
  private_class_method :evaluate_one
end
