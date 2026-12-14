require "yaml"
require_relative "rule_pack"

module Legajo
  # A country pack's connector checks, policies and rule pack, read from country_packs/<country>
  # (c4.md §6.1).
  class CountryPack
    DIRECTORY = File.expand_path("../../../../country_packs", __dir__)

    Input = Data.define(:capability, :subject)
    # A connector check asks its inputs; a derived check also reads document types and turns them,
    # with its inputs, into signals through its derivation.
    Check = Data.define(:inputs, :documents, :derivation, :params) do
      def derived? = !derivation.nil?
    end
    Policy = Data.define(:id, :version, :checks, :required_documents, :optional_documents, :auto_approve,
                         :rfi_max_rounds, :rfi_expires_in_days, :parameters) do
      def document_types = required_documents + optional_documents
    end

    class UnknownPolicy < StandardError; end
    class VersionMismatch < StandardError; end

    attr_reader :country, :version, :checks, :rule_pack, :document_facts

    # Only the deployed version of each pack is on disk; asking for another refuses rather than
    # evaluating a started case with rules it was not pinned to.
    def self.for(country, version: nil)
      @packs ||= {}
      pack = @packs[country] ||= new(country)
      raise VersionMismatch, "#{country} pack #{version} pinned, #{pack.version} deployed" if version && version != pack.version

      pack
    end

    def initialize(country)
      @country = country
      @root = File.join(DIRECTORY, country)
      @version = read("pack.yaml").fetch("version")
      @checks = read("checks.yaml").fetch("checks").transform_values do |definition|
        inputs = definition.fetch("inputs", []).map { Input.new(capability: it.fetch("capability"), subject: it.fetch("subject")) }
        Check.new(inputs:, documents: definition.fetch("documents", []), derivation: definition["derivation"],
                  params: definition.fetch("params", {}))
      end.freeze
      @rule_pack = RulePack.new(read("rules.yaml"), read("rfi/es-AR.yml"))
      @document_facts = read("document_facts.yaml").fetch("documents").freeze
      raise ArgumentError, "#{country} pack names #{read('pack.yaml')['rule_pack']}, rules are #{@rule_pack.version}" unless
        read("pack.yaml")["rule_pack"] == @rule_pack.version
      unknown = checks.keys - @rule_pack.check_codes
      raise ArgumentError, "no rules for checks: #{unknown.join(', ')}" if unknown.any?

      @policies = {}
    end

    def default_policy_id = "pol_#{country}_default"

    # Texts of the verification report template.
    def report_texts = @report_texts ||= read("report/es-AR.yml").freeze

    def policy(id = default_policy_id)
      @policies[id] ||= load_policy(id)
    end

    private

    def load_policy(id)
      raise UnknownPolicy, id unless id.match?(/\A[a-z0-9_]+\z/) && File.exist?(path("policies/#{id}.yaml"))

      data = read("policies/#{id}.yaml")
      policy = Policy.new(id: data.fetch("id"), version: data.fetch("version"), checks: data.fetch("checks"),
                          required_documents: data.dig("documents", "required"),
                          optional_documents: data.dig("documents", "optional"), auto_approve: data.fetch("auto_approve"),
                          rfi_max_rounds: data.fetch("rfi").fetch("max_rounds"),
                          rfi_expires_in_days: data.fetch("rfi").fetch("expires_in_days"),
                          parameters: data.fetch("parameters", {}))
      unknown = policy.checks - checks.keys
      raise ArgumentError, "policy #{id} names unknown checks: #{unknown.join(', ')}" if unknown.any?

      policy
    end

    def read(relative) = YAML.safe_load_file(path(relative))
    def path(relative) = File.join(@root, relative)
  end
end
