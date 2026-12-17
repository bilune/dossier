if ENV["SENTRY_DSN"].present?
  Sentry.init do |config|
    config.dsn = ENV["SENTRY_DSN"]
    config.send_default_pii = false
    config.before_send = ->(event, _hint) { Dossier::SentryScrubber.call(event) }
  end
end
