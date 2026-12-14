require_relative "boot"

require "rails"
require "active_model/railtie"
require "active_job/railtie"
require "active_record/railtie"
require "action_controller/railtie"
require "action_view/railtie"

Bundler.require(*Rails.groups)

module Legajo
  class Application < Rails::Application
    config.load_defaults 8.1
    config.autoload_lib_once(ignore: %w[assets tasks])

    config.active_record.schema_format = :sql
    config.colorize_logging = false
    config.active_job.queue_adapter = :solid_queue
    config.generators.system_tests = nil
    config.generators.test_framework = :rspec

    config.x.repository_root = Rails.root.join("../..").expand_path
  end
end
