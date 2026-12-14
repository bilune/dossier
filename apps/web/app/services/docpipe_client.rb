require "net/http"

# Calls the document pipeline's extraction endpoint (python/src/legajo/docpipe). Answers an
# extraction, a rejection, or nil when the pipeline could not give a trustworthy answer.
module DocpipeClient
  EXTRACTION_SCHEMA = Legajo::Contracts.schema("document_extraction")
  VALIDATION_SCHEMA = Legajo::Contracts.schema("document_validation")
  TIMEOUT_SECONDS = 60
  TRANSPORT_ERRORS = WebhookSender::TRANSPORT_ERRORS

  Answer = Data.define(:status, :body)

  def self.extract(document, as_of: Date.current)
    uri = URI.join(Rails.configuration.x.docpipe_url, "/documents/extract")
    uri.query = URI.encode_www_form(document_type: document.document_type, as_of: as_of.iso8601)
    response = post(uri, document.content)
    answer(response, document)
  rescue *TRANSPORT_ERRORS, JSON::ParserError
    nil
  end

  def self.answer(response, document)
    body = JSON.parse(response.body)
    case response
    in Net::HTTPOK if EXTRACTION_SCHEMA.valid?(body) && body["document_sha256"] == document.sha256
      Answer.new("extracted", body)
    in Net::HTTPUnprocessableEntity if VALIDATION_SCHEMA.valid?(body)
      Answer.new("rejected", body)
    else
      nil
    end
  end

  # The nil proxy address keeps documents off any proxy set in the environment.
  def self.post(uri, body)
    options = { use_ssl: uri.scheme == "https", open_timeout: TIMEOUT_SECONDS, read_timeout: TIMEOUT_SECONDS }
    Net::HTTP.start(uri.hostname, uri.port, nil, nil, nil, nil, options) do |http|
      http.post(uri.request_uri, body, "Content-Type" => "application/pdf")
    end
  end
  private_class_method :answer, :post
end
