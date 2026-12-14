Rails.application.routes.draw do
  get "up" => "rails/health#show", as: :rails_health_check

  namespace :v1, module: "api/v1", defaults: { format: :json } do
    get "_ping", to: "ping#show"
    resources :submissions, only: %i[create show] do
      post :run, on: :member
      get :history, on: :member
      resources :documents, only: :create
      resources :checks, only: :index
      resources :rfi_responses, only: :create
      resource :status, only: :update
      resource :report, only: :show, defaults: { format: :html }
    end
    # Identifiers such as ar.cuit:30799900013 hold dots, which are not formats here.
    resources :entities, only: :show, constraints: { id: %r{[^/]+} } do
      member do
        get :relationships
        get :facts
        get :changes
      end
    end
    resources :persons, only: :show, constraints: { id: %r{[^/]+} } do
      get :roles, on: :member
    end
    resources :webhook_endpoints, only: :create
    post "events/:id/replay", to: "events#replay", as: :event_replay
  end

  namespace :console do
    root "submissions#index"
    get "sign_in", to: "sessions#new"
    post "sign_in", to: "sessions#create"
    delete "sign_out", to: "sessions#destroy"
    resources :submissions, only: %i[index show] do
      get :report, on: :member
      resources :reviews, only: :create
    end
    resources :facts, only: :show
    resources :documents, only: :show do
      get :file, on: :member
    end
  end

  mount MissionControl::Jobs::Engine, at: "/jobs"
end
