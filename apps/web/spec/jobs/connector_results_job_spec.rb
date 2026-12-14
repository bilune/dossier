require "rails_helper"

RSpec.describe ConnectorResultsJob do
  let(:submission) { create(:submission) }
  let(:task) do
    SubmissionRun.start!(submission)
    tax_status_task(submission)
  end
  let(:check_run) { task.check_run.reload }

  def collect = described_class.perform_now

  it "stores the facts with their snapshot and scope, and points the check at them" do
    complete_task(task, outcome: "ok", status: "active")
    collect

    fact = Fact.sole
    expect(fact).to have_attributes(subject: "ar.cuit:30799900013", field: "entity.status", value: "active",
                                    scope: "public", tenant_id: nil, source: "ar_arca_ci",
                                    snapshot_sha256: ConnectorWorkerHelpers::SNAPSHOT, connector_task: task)
    expect(check_run.evidence_refs).to eq([ { "fact_id" => fact.id, "snapshot_sha256" => fact.snapshot_sha256 } ])
  end

  it "indexes each snapshot once, under the connector that fetched it" do
    complete_task(task, outcome: "ok", status: "active")
    collect
    SubmissionRun.start!(second = create(:submission))
    complete_task(second_task = tax_status_task(second), outcome: "ok", status: "active")
    collect

    expect(SourceSnapshot.sole).to have_attributes(sha256: ConnectorWorkerHelpers::SNAPSHOT, connector: "ar_arca_ci",
                                                   operation: "getPersona_v2",
                                                   blob_key: "snapshots/ar_arca_ci/9f/#{ConnectorWorkerHelpers::SNAPSHOT}")
    expect(Fact.pluck(:connector_task_id, :snapshot_sha256)).to contain_exactly(
      [ task.id, ConnectorWorkerHelpers::SNAPSHOT ], [ second_task.id, ConnectorWorkerHelpers::SNAPSHOT ]
    )
  end

  it "indexes a snapshot repeated within one result once" do
    complete_task(task, outcome: "ok", status: "active")
    task.update!(result: task.result.merge("snapshots" => task.result["snapshots"] * 2))
    collect

    expect([ SourceSnapshot.count, Fact.count ]).to eq([ 1, 1 ])
  end

  it "replaces a placeholder index row once the evidence is really stored" do
    SourceSnapshot.create!(sha256: ConnectorWorkerHelpers::SNAPSHOT, connector: "ar_arca_ci", connector_version: "0.0.1",
                           operation: "getPersona_v2", content_type: "text/xml",
                           blob_key: "unstored/#{ConnectorWorkerHelpers::SNAPSHOT}",
                           fetched_at: 1.day.ago, recorded_at: 1.day.ago)
    complete_task(task, outcome: "ok", status: "active")
    collect

    expect(SourceSnapshot.sole.blob_key).to eq("snapshots/ar_arca_ci/9f/#{ConnectorWorkerHelpers::SNAPSHOT}")
  end

  it "rejects a business the tax authority does not know" do
    complete_task(task, outcome: "not_found")
    complete_other_tasks(except: task)
    collect

    expect(check_run).to have_attributes(outcome: "fail", reason_code: "entity_not_found")
    expect(submission.reload.status).to eq("rejected")
  end

  it "rejects an inactive business" do
    complete_task(task, outcome: "ok", status: "inactive")
    complete_other_tasks(except: task)
    collect

    expect(submission.reload.status).to eq("rejected")
  end

  it "leaves the check unverified when the source is down, and asks for the missing documents" do
    complete_task(task, outcome: "unavailable", result: { scope: "public", facts: [], snapshots: [], error_detail: "deadline_exceeded", cached: false })
    complete_other_tasks(except: task)
    collect

    expect(check_run).to have_attributes(outcome: "unverified", reason_code: "source_unavailable")
    expect(submission.reload.status).to eq("pending_rfi")
  end

  it "does not trust a result that breaks its contract" do
    complete_task(task, outcome: "ok", result: { scope: "public", facts: [ { field: "entity.status" } ] })
    collect

    expect(Fact.count).to eq(0)
    expect(check_run).to have_attributes(outcome: "unverified", reason_code: "source_error")
  end

  it "does not trust facts on an unsuccessful outcome" do
    complete_task(task, outcome: "ok", status: "inactive")
    task.update!(outcome: "unavailable")
    complete_other_tasks(except: task)
    collect

    expect(Fact.count).to eq(0)
    expect(submission.reload.status).to eq("pending_rfi")
  end

  it "does not trust facts without a snapshot of the same result" do
    complete_task(task, outcome: "ok", status: "inactive")
    task.update!(result: task.result.merge("snapshots" => []))
    collect

    expect(Fact.count).to eq(0)
    expect(check_run).to have_attributes(outcome: "unverified", reason_code: "source_error")
  end

  it "leaves conflicting statuses unknown in either order" do
    complete_task(task, outcome: "ok", status: "inactive")
    facts = task.result["facts"]
    task.update!(result: task.result.merge("facts" => [ facts.first.merge("value" => nil), facts.first ]))
    collect

    expect(check_run).to have_attributes(outcome: "unverified", reason_code: "status_unknown")
  end

  it "ignores a status about another CUIT" do
    complete_task(task, outcome: "ok", status: "active")
    facts = task.result["facts"].map { it.merge("subject" => [ "ar.cuit", "30712345671" ]) }
    task.update!(result: task.result.merge("facts" => facts))
    collect

    expect(check_run).to have_attributes(outcome: "unverified", reason_code: "status_unknown")
  end

  it "keeps identifiers and fact values out of the SQL log" do
    complete_task(task, outcome: "ok", status: "active")
    facts = task.result["facts"].map { it.merge("value" => "active", "country_ext" => { "ar.cuil" => "20281234561" }) }
    facts << facts.first.merge("field" => "entity.legal_name", "value" => "PAMPA SUR LOGISTICA S.R.L.")
    task.update!(result: task.result.merge("facts" => facts))
    log = StringIO.new
    original, ActiveRecord::Base.logger = ActiveRecord::Base.logger, ActiveSupport::Logger.new(log)
    collect
    ActiveRecord::Base.logger = original

    expect(log.string).to include("INSERT INTO \"facts\"")
    expect(log.string).not_to include("30799900013", "20281234561", "PAMPA SUR")
  end

  it "collects each task once" do
    complete_task(task, outcome: "ok", status: "active")
    2.times { collect }

    expect(Fact.count).to eq(1)
    expect(task.reload.collected_at).to be_present
  end

  it "leaves pending tasks alone" do
    task
    collect

    expect(submission.reload.status).to eq("processing")
  end

  it "collects a case pinned to an undeployed pack version without holding other cases back", :aggregate_failures do
    complete_task(task, outcome: "ok", status: "active")
    submission.update_columns(pack_version: "0.0.9")
    other = create(:submission)
    SubmissionRun.start!(other)
    complete_task(tax_status_task(other), outcome: "ok", status: "inactive")
    complete_other_tasks
    collect

    expect(task.reload.collected_at).to be_present
    expect([ submission.reload.status, other.reload.status ]).to eq(%w[processing rejected])
  end
end
