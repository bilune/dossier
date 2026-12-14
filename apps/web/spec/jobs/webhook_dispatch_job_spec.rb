require "rails_helper"

RSpec.describe WebhookDispatchJob do
  let(:tenant) { create(:tenant) }
  let!(:endpoint) { create(:webhook_endpoint, tenant:) }
  let(:submission) { create(:submission, tenant:) }

  def dispatch = described_class.perform_now

  it "delivers each event signed, with its event ID and a body matching the contract" do
    stub = stub_request(:post, endpoint.url).to_return(status: 200)
    submission

    dispatch

    event = OutboxEvent.sole
    expect(stub.with { |request|
      timestamp = request.headers["Legajo-Timestamp"]
      request.headers["Legajo-Event-Id"] == event.public_id &&
        request.headers["Legajo-Signature"] == WebhookSender.signature(endpoint.signing_secret, timestamp, request.body) &&
        RequestContract::DOCUMENT.schema("WebhookEvent").valid?(JSON.parse(request.body))
    }).to have_been_requested.once
    expect(WebhookDelivery.sole).to have_attributes(status: "delivered", attempts: 1, last_response_code: 200)
  end

  it "never delivers to another tenant's endpoints" do
    other_endpoint = create(:webhook_endpoint)
    stub_request(:post, endpoint.url).to_return(status: 200)
    submission

    dispatch

    expect(WebhookDelivery.where(webhook_endpoint: other_endpoint)).to be_empty
    expect(a_request(:post, other_endpoint.url)).not_to have_been_made
  end

  it "retries a failed delivery after the backoff" do
    stub_request(:post, endpoint.url).to_return({ status: 500 }, { status: 200 })
    submission
    dispatch

    delivery = WebhookDelivery.sole
    expect(delivery).to have_attributes(status: "pending", attempts: 1, last_response_code: 500,
                                        next_attempt_at: be >= 9.seconds.from_now)

    dispatch
    expect(delivery.reload.attempts).to eq(1)

    travel_to(delivery.next_attempt_at + 1.second) { dispatch }
    expect(delivery.reload).to have_attributes(status: "delivered", attempts: 2)
  end

  it "gives up after the last attempt" do
    stub_request(:post, endpoint.url).to_timeout
    submission
    dispatch
    delivery = WebhookDelivery.sole

    (WebhookDelivery::MAX_ATTEMPTS - 1).times { travel_to(delivery.reload.next_attempt_at + 1.second) { dispatch } }

    expect(delivery.reload).to have_attributes(status: "failed", attempts: WebhookDelivery::MAX_ATTEMPTS)
    expect(a_request(:post, endpoint.url)).to have_been_made.times(WebhookDelivery::MAX_ATTEMPTS)
  end

  it "does not send a delivery whose lease is held by another run" do
    stub_request(:post, endpoint.url).to_return(status: 200)
    submission
    allow(WebhookSender).to receive(:call)
    dispatch
    delivery = WebhookDelivery.sole

    dispatch

    expect(WebhookSender).to have_received(:call).once
    travel_to(delivery.reload.next_attempt_at + 1.second) { dispatch }
    expect(WebhookSender).to have_received(:call).twice
  end

  it "caps the backoff at one hour" do
    expect((1..3).map { WebhookDelivery.backoff(it) }).to eq([ 10.seconds, 20.seconds, 40.seconds ])
    expect(WebhookDelivery.backoff(20)).to eq(1.hour)
  end
end
