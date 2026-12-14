# Starts a submission's verification and finishes it once its checks are evaluated. The check list is
# fixed to one check until the planner (#21) derives it from a policy and the country pack.
module SubmissionRun
  class InvalidStatus < StandardError; end

  # Auto-approve is off by default (c4.md §4.4): a run that fails no check waits for a human.
  def self.start!(submission)
    submission.with_lock do
      raise InvalidStatus, "only a pending submission can run" unless submission.status == "pending"

      Legajo::Tracing.tracer.in_span("verification.run", attributes: span_attributes(submission)) do
        submission.transition_to!("processing")
        check_run = CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code: BusinessExistence::CODE,
                                     state: "running")
        ConnectorTask.dispatch!(check_run:, capability: BusinessExistence::CAPABILITY, country: submission.country_code,
                                identifiers: [ [ "ar.cuit", submission.tax_id ] ])
      end
    end
  end

  def self.finish!(submission)
    outcomes = CheckRun.where(submission:).pluck(:state, :outcome)
    return unless outcomes.all? { |state, _| state == "completed" }

    submission.transition_to!(outcomes.any? { |_, outcome| outcome == "fail" } ? "rejected" : "needs_review")
  end

  def self.span_attributes(submission)
    { "legajo.submission_id" => submission.public_id, "legajo.tenant_id" => submission.tenant_id,
      "legajo.country" => submission.country_code }
  end
  private_class_method :span_attributes
end
