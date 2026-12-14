# A person node (c4.md §5.1), keyed on the DNI: only its key; what is known about them lives in facts
# and relationships.
class Person < ApplicationRecord
  self.table_name = "persons"

  has_many :identifiers, -> { where(subject_type: "person") }, foreign_key: :subject_id, inverse_of: false,
                                                                dependent: :restrict_with_exception

  def node_type = "person"

  def roles = Relationship.where(holder_type: "person", holder_id: id)
end
