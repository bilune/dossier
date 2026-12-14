module ApiHelpers
  def api_headers(tenant, extra = {})
    _key, token = ApiKey.issue!(tenant:)
    { "apiKey" => token, "Content-Type" => "application/json" }.merge(extra)
  end
end

RSpec.configure do |config|
  config.include ApiHelpers, type: :request
end
