module WebhookEndpointSerializer
  def self.call(endpoint, include_secret: false)
    json = { id: endpoint.public_id, url: endpoint.url, created_at: endpoint.created_at.iso8601(6) }
    include_secret ? json.merge(secret: endpoint.signing_secret) : json
  end
end
