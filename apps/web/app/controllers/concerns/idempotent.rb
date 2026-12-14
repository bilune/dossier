# Replays the stored response of a POST repeated with the same Idempotency-Key. Runs inside the
# tenant scope's transaction, so the key, the effect and the stored response commit or roll back
# together.
module Idempotent
  extend ActiveSupport::Concern

  HEADER = "Idempotency-Key".freeze
  MAX_KEY_LENGTH = 255

  class_methods do
    def idempotent(*actions)
      around_action :idempotently, only: actions
    end
  end

  private

  def idempotently
    key = request.headers[HEADER]
    return yield if key.nil?
    unless key.strip.present? && key.length <= MAX_KEY_LENGTH
      return render_error(:unprocessable_content, "invalid_request", "Idempotency-Key must have 1 to #{MAX_KEY_LENGTH} characters")
    end

    digest = request_digest
    claimed = IdempotencyKey.claim(tenant: current_tenant, key:, request_digest: digest)
    return replay_stored(IdempotencyKey.find_by!(tenant: current_tenant, key:), digest) unless claimed

    yield
    claimed.update!(response_status: response.status, response_body: response.body)
  end

  # Bodies and query values are hashed one by one, so arbitrary bytes can neither break the join nor
  # shift a delimiter.
  def request_digest
    parts = [ request.raw_post, *idempotency_query ].map { OpenSSL::Digest::SHA256.hexdigest(it.to_s.b) }
    OpenSSL::Digest::SHA256.hexdigest([ request.method, request.path, *parts ].join("\n"))
  end

  # Query parameters that change what the request does; the rest of the query string (tracking
  # parameters a retry may add) does not count.
  def idempotency_query = []

  def replay_stored(stored, digest)
    unless stored.request_digest == digest
      return render_error(:unprocessable_content, "idempotency_key_reused", "Idempotency-Key was used for a different request")
    end

    render json: stored.response_body, status: stored.response_status
  end
end
