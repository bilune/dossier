module OpenapiContract
  include Committee::Rails::Test::Methods

  def committee_options
    @committee_options ||= {
      schema_path: Rails.application.config.x.repository_root.join("contracts/openapi/v1.yaml").to_s,
      parse_response_by_content_type: true,
      strict_reference_validation: true
    }
  end
end

RSpec.configure do |config|
  config.include OpenapiContract, type: :request
end
