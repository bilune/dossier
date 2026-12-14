namespace :demo do
  desc "Create the demo tenant, enabled for auto-approve, and print a new API key for it (make demo)"
  task api_key: :environment do
    tenant = Tenant.find_or_create_by!(name: "Demo tenant")
    tenant.update!(auto_approve_enabled: true)
    _key, token = ApiKey.issue!(tenant:)
    puts token
  end
end
