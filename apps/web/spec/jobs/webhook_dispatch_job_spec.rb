require "rails_helper"

RSpec.describe WebhookDispatchJob do
  let(:tenant) { create(:tenant) }
  let!(:endpoint) { create(:webhook_endpoint, tenant:) }
  let(:submission) { create(:submission, tenant:) }

  def dispatch = described_class.perform_now

  # Recomputes the signature independently of WebhookSender.
  def signed_event?(request, event)
    timestamp = request.headers["Dossier-Timestamp"]
    expected = OpenSSL::HMAC.hexdigest(OpenSSL::Digest.new("SHA256"), endpoint.signing_secret, "#{timestamp}.#{request.body}")
    timestamp.match?(/\A\d{10}\z/) && (Time.current.to_i - timestamp.to_i).abs < 5 &&
      request.headers["Dossier-Event-Id"] == event.public_id &&
      request.headers["Dossier-Signature"] == "v1=#{expected}" &&
      RequestContract::DOCUMENT.schema("WebhookEvent").valid?(JSON.parse(request.body))
  end

  it "delivers each event signed, with its event ID and a body matching the contract" do
    stub = stub_request(:post, endpoint.url).to_return(status: 200)
    submission

    dispatch

    event = OutboxEvent.sole
    expect(stub.with { |request| signed_event?(request, event) }).to have_been_requested.once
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

  it "records a malformed HTTP answer as a failure and keeps sending the rest" do
    second = create(:webhook_endpoint, tenant:)
    stub_request(:post, endpoint.url).to_raise(Net::HTTPBadResponse)
    stub_request(:post, second.url).to_return(status: 200)
    submission

    dispatch

    expect(WebhookDelivery.find_by!(webhook_endpoint: endpoint)).to have_attributes(status: "pending", last_error: "Net::HTTPBadResponse")
    expect(WebhookDelivery.find_by!(webhook_endpoint: second).status).to eq("delivered")
  end

  it "fails a delivery whose last attempt was abandoned without sending it again" do
    stub_request(:post, endpoint.url).to_return(status: 200)
    submission
    allow(WebhookSender).to receive(:call)
    dispatch
    WebhookDelivery.sole.update!(attempts: WebhookDelivery::MAX_ATTEMPTS, next_attempt_at: 1.second.ago)

    dispatch

    expect(WebhookDelivery.sole).to have_attributes(status: "failed", last_error: "lease_expired")
    expect(WebhookSender).to have_received(:call).once
  end

  it "drops the late result of a sender whose lease was taken over" do
    submission
    allow(WebhookSender).to receive(:call)
    dispatch
    stale = WebhookDelivery.sole
    WebhookDelivery.where(id: stale.id).update_all(attempts: stale.attempts + 1)

    stale.record_success!(200)

    expect(stale.reload.status).to eq("pending")
  end

  it "delivers to IPv6 loopback endpoints" do
    ipv6 = create(:webhook_endpoint, tenant:, url: "http://[::1]:8099/hooks")
    endpoint.update!(disabled_at: Time.current)
    stub_request(:post, ipv6.url).to_return(status: 204)
    submission

    dispatch

    expect(WebhookDelivery.sole.status).to eq("delivered")
  end

  it "connects directly, ignoring any proxy in the environment" do
    submission
    allow(Net::HTTP).to receive(:start).and_return(Net::HTTPOK.new("1.1", "200", "OK"))

    dispatch

    expect(Net::HTTP).to have_received(:start).with("hooks.example.test", 443, nil, nil, nil, nil, hash_including(use_ssl: true))
  end

  it "caps the backoff at one hour" do
    expect((1..3).map { WebhookDelivery.backoff(it) }).to eq([ 10.seconds, 20.seconds, 40.seconds ])
    expect(WebhookDelivery.backoff(20)).to eq(1.hour)
  end
end
