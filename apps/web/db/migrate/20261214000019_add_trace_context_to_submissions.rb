# The W3C trace context of a submission's run, so the jobs, workers and timers that move the case
# later join the same trace (c4.md §7.1).
class AddTraceContextToSubmissions < ActiveRecord::Migration[8.1]
  def change
    add_column :submissions, :trace_context, :jsonb, null: false, default: {}
  end
end
