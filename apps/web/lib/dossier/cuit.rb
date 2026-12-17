module Dossier
  # CUIT and CUIL: 11 digits whose last one is a mod-11 check digit over the first ten.
  module Cuit
    WEIGHTS = [ 5, 4, 3, 2, 7, 6, 5, 4, 3, 2 ].freeze

    # Returns :invalid_format, :invalid_check_digit or nil for a valid value.
    def self.error(value)
      digits = value.to_s.delete("-")
      return :invalid_format unless digits.match?(/\A\d{11}\z/)

      :invalid_check_digit unless check_digit(digits[0, 10]) == digits[10].to_i
    end

    def self.normalize(value)
      value.to_s.delete("-")
    end

    # A remainder of 10 has no valid digit, so no body ending that way is a valid CUIT.
    def self.check_digit(body)
      remainder = 11 - body.chars.zip(WEIGHTS).sum { |digit, weight| digit.to_i * weight } % 11
      { 11 => 0, 10 => nil }.fetch(remainder, remainder)
    end
  end
end
