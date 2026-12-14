module Console
  class SessionsController < ApplicationController
    layout "console"

    def new; end

    def create
      key = ApiKey.authenticate(params[:api_key].to_s.strip)
      reviewer = params[:reviewer].to_s.strip
      unless key && reviewer.present? && reviewer.length <= Review::MAX_REVIEWER_LENGTH
        flash.now[:alert] = "Sign-in failed: check the API key and enter your name."
        return render :new, status: :unprocessable_content
      end

      reset_session
      session[:console] = { "api_key_id" => key.id, "reviewer" => reviewer }
      redirect_to console_root_path
    end

    def destroy
      reset_session
      redirect_to console_sign_in_path
    end
  end
end
