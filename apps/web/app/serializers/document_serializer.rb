module DocumentSerializer
  def self.call(document)
    {
      id: document.public_id,
      document_type: document.document_type,
      status: document.status,
      sha256: document.sha256,
      byte_size: document.byte_size,
      created_at: document.created_at.iso8601(6)
    }
  end
end
