namespace :demo do
  desc "Create a tenant and print a new API key for it (used by make demo)"
  task api_key: :environment do
    tenant = Tenant.find_or_create_by!(name: "Demo tenant")
    _key, token = ApiKey.issue!(tenant:)
    puts token
  end
end
