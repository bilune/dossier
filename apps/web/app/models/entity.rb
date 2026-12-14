# A company node (c4.md §5.1): only its key; what is known about it lives in facts and relationships.
class Entity < ApplicationRecord
  has_many :identifiers, -> { where(subject_type: "entity") }, foreign_key: :subject_id, inverse_of: false,
                                                                dependent: :restrict_with_exception
  has_many :relationships, dependent: :restrict_with_exception

  def node_type = "entity"
end
