class Maccheck < Formula
  desc "One-command health and buyability check for refurbished Macs"
  homepage "https://github.com/yeswaraditya/maccheck"
  url "https://github.com/yeswaraditya/maccheck/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "96c4597c2cdda3b9d570f41d25cd076ce5871dcd43de945a86ce4d78e4521a92"
  license "MIT"

  depends_on "python@3.12"

  def install
    bin.install "maccheck.py" => "maccheck"
  end

  test do
    system "#{bin}/maccheck"
  end
end
