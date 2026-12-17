require "rails_helper"

RSpec.describe Dossier::SentryScrubber do
  def chained_error
    begin
      raise "dni 28.123.456"
    rescue RuntimeError
      raise ArgumentError, "cuit 20281234561 rejected"
    end
  rescue ArgumentError => e
    e
  end

  it "masks identifiers in the message and in chained exception values" do
    event = Sentry::ErrorEvent.new(configuration: Sentry::Configuration.new)
    event.message = "lookup 30-71234567-1 failed"
    event.add_exception_interface(chained_error, mechanism: Sentry::Mechanism.new)

    described_class.call(event)

    texts = [ event.to_h[:message], *event.to_h.dig(:exception, :values).pluck(:value) ]
    expect(texts.size).to eq(3)
    expect(texts).to all(include("****"))
    expect(texts.join).not_to match(/\d{7}/)
  end
end
