require "net/http"

# Calls the document pipeline (python/src/dossier/docpipe): instant validation and classification
# first, then extraction of an accepted file. Answers nil when the pipeline gave no trustworthy
# answer about this very document.
module DocpipeClient
  EXTRACTION_SCHEMA = Dossier::Contracts.schema("document_extraction")
  VALIDATION_SCHEMA = Dossier::Contracts.schema("document_validation")
  PAGES_SCHEMA = Dossier::Contracts.schema("document_pages")
  TIMEOUT_SECONDS = 30
  # Net::HTTP's timeouts bound each read; this bounds both calls below the extraction job's lease.
  DEADLINE_SECONDS = 90
  PAGE_TEXT_TIMEOUT_SECONDS = 5
  TRANSPORT_ERRORS = WebhookSender::TRANSPORT_ERRORS

  Answer = Data.define(:status, :validation, :extraction)

  def self.call(document, as_of:)
    Timeout.timeout(DEADLINE_SECONDS) do
      validation = validate(document) or next
      next Answer.new("rejected", validation, nil) if validation["status"] == "rejected"

      extraction = extract(document, as_of) or next
      Answer.new("extracted", validation, extraction)
    end
  rescue *TRANSPORT_ERRORS
    nil
  end

  # The text of each page, which extraction spans are offsets into; nil when the pipeline cannot
  # answer quickly, so a console page still renders without it.
  def self.page_texts(document)
    body = post("/documents/pages", {}, document.content, Net::HTTPOK, timeout: PAGE_TEXT_TIMEOUT_SECONDS)
    body["pages"].to_h { [ Integer(it["number"]), it["text"] ] } if PAGES_SCHEMA.valid?(body)
  rescue *TRANSPORT_ERRORS
    nil
  end

  def self.validate(document)
    body = post("/documents/validate", { declared_type: document.document_type }, document.content, Net::HTTPOK)
    body if VALIDATION_SCHEMA.valid?(body) && body["sha256"] == document.sha256 &&
            body["declared_type"] == document.document_type
  end

  def self.extract(document, as_of)
    body = post("/documents/extract", { document_type: document.document_type, as_of: as_of.iso8601 }, document.content,
                Net::HTTPOK)
    body if EXTRACTION_SCHEMA.valid?(body) && body["document_sha256"] == document.sha256 &&
            body["document_type"] == document.document_type
  end

  # The parsed JSON body of an answer with the expected status, else nil. The nil proxy address
  # keeps documents off any proxy set in the environment.
  def self.post(path, query, body, expected, timeout: TIMEOUT_SECONDS)
    uri = URI.join(Rails.configuration.x.docpipe_url, path)
    uri.query = URI.encode_www_form(query) if query.any?
    options = { use_ssl: uri.scheme == "https", open_timeout: timeout, read_timeout: timeout }
    response = Net::HTTP.start(uri.hostname, uri.port, nil, nil, nil, nil, options) do |http|
      http.post(uri.request_uri, body, { "Content-Type" => "application/pdf", **Dossier::Tracing.carrier })
    end
    JSON.parse(response.body) if response.is_a?(expected) && response.body.present?
  rescue JSON::ParserError
    nil
  end
  private_class_method :validate, :extract, :post
end
