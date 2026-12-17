require "net/http"

# Sends one delivery. The signature covers "<timestamp>.<body>", so a consumer can reject replayed or
# stale requests by timestamp and dedupe repeated deliveries by event ID.
module WebhookSender
  TIMEOUT_SECONDS = 10
  # Net::HTTP's timeouts bound each read, not the whole exchange; this bounds it below the lease.
  DEADLINE_SECONDS = 30
  TRANSPORT_ERRORS = [
    Timeout::Error, SystemCallError, IOError, SocketError, OpenSSL::SSL::SSLError,
    Net::ProtocolError, Net::HTTPBadResponse, Net::HTTPHeaderSyntaxError
  ].freeze

  def self.call(delivery)
    endpoint = delivery.webhook_endpoint
    uri = URI.parse(endpoint.url)
    return delivery.record_failure!(error: "destination_not_allowed") unless WebhookEndpoint.allowed_uri?(uri)

    body = delivery.outbox_event.payload.to_json
    response = Timeout.timeout(DEADLINE_SECONDS) { post(uri, body, headers(delivery.outbox_event, endpoint, body)) }
    if response.is_a?(Net::HTTPSuccess)
      delivery.record_success!(response.code.to_i)
    else
      delivery.record_failure!(code: response.code.to_i)
    end
  rescue *TRANSPORT_ERRORS => error
    delivery.record_failure!(error: error.class.name)
  end

  def self.signature(secret, timestamp, body)
    "v1=#{OpenSSL::HMAC.hexdigest('SHA256', secret, "#{timestamp}.#{body}")}"
  end

  def self.headers(event, endpoint, body)
    timestamp = Time.current.to_i.to_s
    {
      "Content-Type" => "application/json",
      "User-Agent" => "dossier-webhooks/1",
      "Dossier-Event-Id" => event.public_id,
      "Dossier-Timestamp" => timestamp,
      "Dossier-Signature" => signature(endpoint.signing_secret, timestamp, body)
    }
  end

  # The nil proxy address keeps deliveries off any proxy set in the environment, which could carry a
  # payload outside the local stack.
  def self.post(uri, body, headers)
    options = { use_ssl: uri.scheme == "https", open_timeout: TIMEOUT_SECONDS, read_timeout: TIMEOUT_SECONDS }
    Net::HTTP.start(uri.hostname, uri.port, nil, nil, nil, nil, options) do |http|
      http.post(uri.request_uri, body, headers)
    end
  end
  private_class_method :headers, :post
end
