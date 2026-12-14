class AddIntakeToSubmissions < ActiveRecord::Migration[8.1]
  def change
    change_table :submissions, bulk: true do |t|
      t.string :tax_id, null: false
      t.string :external_id
    end
    add_check_constraint :submissions,
      "status IN ('pending', 'processing', 'needs_review', 'pending_rfi', 'approved', 'rejected')",
      name: "submissions_status"
  end
end
