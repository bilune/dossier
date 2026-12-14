FactoryBot.define do
  factory :webhook_endpoint do
    tenant
    sequence(:url) { |n| "https://hooks.example.test/endpoint-#{n}" }
  end
end
