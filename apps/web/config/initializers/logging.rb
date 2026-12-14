unless Rails.env.test?
  logger = ActiveSupport::Logger.new($stdout)
  logger.formatter = Legajo::JsonLogFormatter.new
  Rails.logger = ActiveSupport::TaggedLogging.new(logger)
end
