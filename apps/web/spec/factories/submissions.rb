FactoryBot.define do
  factory :submission do
    tenant
    country_code { "ar" }
    tax_id { "30799900013" }
  end
end
