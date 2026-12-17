module Dossier
  # Person and company names as order-free token sets: accents, case, punctuation, Spanish particles
  # and legal forms do not matter. Dots join (S.R.L. is SRL); other punctuation separates.
  module Names
    PARTICLES = %w[DE DEL LA LAS LOS Y DA DI VON VAN EL].freeze
    LEGAL_FORMS = %w[SA SRL SAS SAU SAIC SACI SC SE LTD LLC INC CORP].freeze
    EQUAL = 1.0
    CONTAINED = 0.9
    MIN_CONTAINED_TOKENS = 2

    def self.tokens(name)
      ascii = name.to_s.unicode_normalize(:nfkd).delete(".").gsub(/\p{Mn}/, "").upcase
      ascii.gsub(/[^A-Z0-9]+/, " ").split.uniq - PARTICLES - LEGAL_FORMS
    end

    def self.normalize(name) = tokens(name).sort.join(" ")

    # 1.0 for the same tokens, 0.9 when one name holds all of the other's tokens and they are at
    # least two, else 0.
    def self.score(a, b)
      left, right = tokens(a), tokens(b)
      return 0.0 if left.empty? || right.empty?
      return EQUAL if left.sort == right.sort

      shorter, longer = [ left, right ].sort_by(&:size)
      shorter.size >= MIN_CONTAINED_TOKENS && (shorter - longer).empty? ? CONTAINED : 0.0
    end
  end
end
