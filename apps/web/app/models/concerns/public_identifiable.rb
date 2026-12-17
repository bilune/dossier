module PublicIdentifiable
  extend ActiveSupport::Concern

  class_methods do
    attr_reader :public_id_prefix

    def find_by_public_id!(public_id)
      find(Dossier::PublicId.parse(public_id_prefix, public_id) || raise(ActiveRecord::RecordNotFound))
    end

    private

    def public_id_prefix=(prefix)
      @public_id_prefix = prefix
    end
  end

  def public_id = Dossier::PublicId.generate(self.class.public_id_prefix, id)
end
