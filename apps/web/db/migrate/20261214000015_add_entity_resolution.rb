# Entity resolution (#35): extracted document values become facts, and facts resolve to company and
# person nodes linked by scoped relationships (c4.md §5.1).
class AddEntityResolution < ActiveRecord::Migration[8.1]
  def change
    add_index :documents, %i[tenant_id id], unique: true
    change_table :facts, bulk: true do |t|
      t.uuid :document_id
      t.jsonb :document_span
    end
    add_index :facts, :document_id
    add_foreign_key :facts, :documents, column: %i[tenant_id document_id], primary_key: %i[tenant_id id]
    add_check_constraint :facts, "document_id IS NULL OR scope = 'tenant'", name: "facts_documents_are_tenant"

    # Nodes are keys only: everything descriptive is a fact, an identifier or a relationship.
    %i[entities persons].each do |nodes|
      create_table nodes, id: :uuid do |t|
        t.string :country, null: false
        t.string :primary_identifier, null: false, index: { unique: true }
        t.datetime :created_at, null: false
      end
    end

    # An identifier is scoped like the fact it was learned from: a CUIL read from one tenant's document
    # is not shown to another.
    create_table :identifiers, id: :uuid do |t|
      t.string :subject_type, null: false
      t.uuid :subject_id, null: false
      t.string :scheme, null: false
      t.string :value, null: false
      t.string :scope, null: false
      t.uuid :tenant_id
      t.datetime :created_at, null: false
    end
    add_index :identifiers, %i[scheme value scope tenant_id], unique: true, nulls_not_distinct: true
    add_index :identifiers, %i[subject_type subject_id]
    add_foreign_key :identifiers, :tenants
    add_check_constraint :identifiers, "subject_type IN ('entity', 'person')", name: "identifiers_subject_type"
    add_check_constraint :identifiers, "(scope = 'public' AND tenant_id IS NULL) OR (scope = 'tenant' AND tenant_id IS NOT NULL)",
                         name: "identifiers_scope"

    create_table :relationships, id: :uuid do |t|
      t.string :kind, null: false
      t.references :entity, type: :uuid, null: false, foreign_key: true, index: false
      t.string :holder_type, null: false
      t.uuid :holder_id, null: false
      t.string :name
      t.string :role
      t.decimal :percentage, precision: 7, scale: 4
      t.jsonb :powers, null: false, default: []
      t.date :valid_from
      t.date :valid_to
      t.references :fact, type: :uuid, null: false, foreign_key: true
      t.string :scope, null: false
      t.uuid :tenant_id
      t.string :source, null: false
      t.datetime :observed_at, null: false
    end
    add_index :relationships, %i[entity_id kind]
    add_index :relationships, %i[holder_type holder_id kind]
    add_foreign_key :relationships, :tenants
    add_check_constraint :relationships, "kind IN ('officer', 'owner', 'attorney')", name: "relationships_kind"
    add_check_constraint :relationships, "holder_type IN ('entity', 'person')", name: "relationships_holder_type"
    add_check_constraint :relationships, "(scope = 'public' AND tenant_id IS NULL) OR (scope = 'tenant' AND tenant_id IS NOT NULL)",
                         name: "relationships_scope"

    create_table :resolution_proposals, id: :uuid do |t|
      t.string :kind, null: false
      t.references :entity, type: :uuid, null: false, foreign_key: true
      t.references :person, type: :uuid, null: false, foreign_key: { to_table: :persons }
      t.string :name, null: false
      t.decimal :score, precision: 4, scale: 3, null: false
      t.references :fact, type: :uuid, null: false, foreign_key: true
      t.string :scope, null: false
      t.uuid :tenant_id
      t.datetime :created_at, null: false
    end
    add_foreign_key :resolution_proposals, :tenants
    add_check_constraint :resolution_proposals, "kind IN ('officer', 'owner', 'attorney')", name: "resolution_proposals_kind"
    add_check_constraint :resolution_proposals,
                         "(scope = 'public' AND tenant_id IS NULL) OR (scope = 'tenant' AND tenant_id IS NOT NULL)",
                         name: "resolution_proposals_scope"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE identifiers ENABLE ROW LEVEL SECURITY;
          CREATE POLICY public_or_own_tenant ON identifiers FOR SELECT TO dossier_api
            USING (scope = 'public' OR tenant_id::text = current_setting('app.tenant_id', true));
          ALTER TABLE relationships ENABLE ROW LEVEL SECURITY;
          CREATE POLICY public_or_own_tenant ON relationships FOR SELECT TO dossier_api
            USING (scope = 'public' OR tenant_id::text = current_setting('app.tenant_id', true));
          ALTER TABLE resolution_proposals ENABLE ROW LEVEL SECURITY;
          CREATE POLICY public_or_own_tenant ON resolution_proposals FOR SELECT TO dossier_api
            USING (scope = 'public' OR tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute <<~SQL
          DROP POLICY public_or_own_tenant ON resolution_proposals;
          DROP POLICY public_or_own_tenant ON relationships;
          DROP POLICY public_or_own_tenant ON identifiers;
        SQL
      end
    end
  end
end
