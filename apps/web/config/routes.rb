Rails.application.routes.draw do
  get "up" => "rails/health#show", as: :rails_health_check

  namespace :v1, module: "api/v1", defaults: { format: :json } do
    get "_ping", to: "ping#show"
    resources :submissions, only: %i[create show]
  end

  mount MissionControl::Jobs::Engine, at: "/jobs"
end
