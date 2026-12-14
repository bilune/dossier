# A raw source answer kept write-once in the evidence bucket under `blob_key`; facts reference it by
# SHA-256 (ADR 0003).
class SourceSnapshot < ApplicationRecord
  self.primary_key = "sha256"

  has_many :facts, foreign_key: :snapshot_sha256, inverse_of: false, dependent: :restrict_with_exception
end
