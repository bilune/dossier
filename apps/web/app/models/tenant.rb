class Tenant < ApplicationRecord
  has_many :api_keys, dependent: :destroy
  has_many :submissions, dependent: :restrict_with_exception

  validates :name, presence: true
end
