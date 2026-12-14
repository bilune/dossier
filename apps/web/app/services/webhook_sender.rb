require "net/http"

# Sends one delivery. The signature covers "<timestamp>.<body>", so a consumer can reject replayed or
# stale requests by timestamp and dedupe repeated deliveries by event ID.
module WebhookSender
  TIMEOUT_SECONDS = 10

  def self.call(delivery)
    endpoint = delivery.webhook_endpoint
    body = delivery.outbox_event.payload.to_json
    response = post(URI.parse(endpoint.url), body, headers(delivery.outbox_event, endpoint, body))
    if response.is_a?(Net::HTTPSuccess)
      delivery.record_success!(response.code.to_i)
    else
      delivery.record_failure!(code: response.code.to_i)
    end
  rescue Timeout::Error, SystemCallError, IOError, SocketError, OpenSSL::SSL::SSLError, Net::ProtocolError => error
    delivery.record_failure!(error: error.class.name)
  end

  def self.signature(secret, timestamp, body)
    "v1=#{OpenSSL::HMAC.hexdigest('SHA256', secret, "#{timestamp}.#{body}")}"
  end

  def self.headers(event, endpoint, body)
    timestamp = Time.current.to_i.to_s
    {
      "Content-Type" => "application/json",
      "User-Agent" => "legajo-webhooks/1",
      "Legajo-Event-Id" => event.public_id,
      "Legajo-Timestamp" => timestamp,
      "Legajo-Signature" => signature(endpoint.signing_secret, timestamp, body)
    }
  end

  def self.post(uri, body, headers)
    Net::HTTP.start(uri.host, uri.port, use_ssl: uri.scheme == "https",
                                        open_timeout: TIMEOUT_SECONDS, read_timeout: TIMEOUT_SECONDS) do |http|
      http.post(uri.request_uri, body, headers)
    end
  end
  private_class_method :headers, :post
end
