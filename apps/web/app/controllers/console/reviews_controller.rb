module Console
  class ReviewsController < BaseController
    def create
      submission = find_submission(params[:submission_id])
      Review.record!(submission, action: params[:review_action].to_s, reason: params[:reason], reviewer: current_reviewer,
                                 channel: "console", checks: Array(params[:checks]), decision_id: params[:decision_id].presence)
      redirect_to console_submission_path(submission.public_id), notice: "Review recorded."
    rescue Review::NotReviewable, Review::Invalid => error
      redirect_to console_submission_path(params[:submission_id]), alert: error.message
    end
  end
end
