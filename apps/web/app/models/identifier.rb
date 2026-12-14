# Every known identifier of a node, unique per scheme and value. A person's CUIT is stored as
# `ar.cuil`: both are the same eleven digits around the DNI.
class Identifier < ApplicationRecord
  def subject_key = Fact.subject_key(scheme, value)
end
