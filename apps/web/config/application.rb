require_relative "boot"

require "rails"
require "active_model/railtie"
require "active_job/railtie"
require "active_record/railtie"
require "action_controller/railtie"
require "action_view/railtie"

Bundler.require(*Rails.groups)

module Dossier
  class Application < Rails::Application
    config.load_defaults 8.1
    config.autoload_lib_once(ignore: %w[assets tasks])

    config.active_record.schema_format = :sql
    config.colorize_logging = false
    config.active_job.queue_adapter = :solid_queue
    config.generators.system_tests = nil
    config.generators.test_framework = :rspec

    # Set here rather than in an initializer so every framework component inherits the redacting
    # logger and Mission Control reads its credentials before the engine initializes.
    unless Rails.env.test?
      require_relative "../lib/dossier/redactor"
      require_relative "../lib/dossier/json_log_formatter"
      config.logger = ActiveSupport::TaggedLogging.new(
        ActiveSupport::Logger.new($stdout).tap { |logger| logger.formatter = Dossier::JsonLogFormatter.new }
      )
    end
    config.mission_control.jobs.http_basic_auth_user = "jobs"
    config.mission_control.jobs.http_basic_auth_password = ENV.fetch("DOSSIER_JOBS_PASSWORD", nil)

    config.x.repository_root = Rails.root.join("../..").expand_path
    config.x.docpipe_url = ENV.fetch("DOSSIER_DOCPIPE_URL", "http://localhost:8091")
    # Shorter bases make the outage-and-recovery flow watchable in a demo (ADR 0008 sets 15 minutes).
    config.x.recheck_base_delay = Integer(ENV.fetch("DOSSIER_RECHECK_BASE_SECONDS", "900"), 10).seconds
    raise ArgumentError, "DOSSIER_RECHECK_BASE_SECONDS must be positive" unless config.x.recheck_base_delay.positive?
    # The date runs pin instead of today, so a demo of the synthetic dataset sees its documents as
    # valid on the dataset's date; never in production.
    config.x.reference_date = ENV["DOSSIER_REFERENCE_DATE"].presence&.then { Date.iso8601(it) }
    raise ArgumentError, "DOSSIER_REFERENCE_DATE is not allowed in production" if config.x.reference_date && Rails.env.production?
  end
end
