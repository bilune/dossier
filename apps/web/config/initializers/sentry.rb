if ENV["SENTRY_DSN"].present?
  Sentry.init do |config|
    config.dsn = ENV["SENTRY_DSN"]
    config.send_default_pii = false
    config.before_send = lambda do |event, _hint|
      event.message = Legajo::Redactor.redact(event.message) if event.message
      event
    end
  end
end
