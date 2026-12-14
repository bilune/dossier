namespace :db do
  desc "Apply db/grants.sql, which structure.sql cannot carry"
  task grants: :load_config do
    ActiveRecord::Base.connection.execute(Rails.root.join("db/grants.sql").read)
  end
end

%w[db:migrate db:schema:load db:prepare].each do |name|
  Rake::Task[name].enhance do
    Rake::Task["db:grants"].reenable
    Rake::Task["db:grants"].invoke
  end
end
