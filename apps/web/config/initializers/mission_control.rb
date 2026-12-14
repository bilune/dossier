Rails.application.configure do
  config.mission_control.jobs.http_basic_auth_user = "jobs"
  config.mission_control.jobs.http_basic_auth_password = ENV.fetch("LEGAJO_JOBS_PASSWORD", nil)
end
