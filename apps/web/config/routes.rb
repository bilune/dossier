Rails.application.routes.draw do
  get "up" => "rails/health#show", as: :rails_health_check

  namespace :v1, module: "api/v1", defaults: { format: :json } do
    get "_ping", to: "ping#show"
    resources :submissions, only: %i[create show] do
      post :run, on: :member
      resources :documents, only: :create
      resources :checks, only: :index
      resources :rfi_responses, only: :create
    end
    resources :webhook_endpoints, only: :create
    post "events/:id/replay", to: "events#replay", as: :event_replay
  end

  mount MissionControl::Jobs::Engine, at: "/jobs"
end
