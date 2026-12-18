class Maccheck < Formula
  desc "One-command health and buyability check for refurbished Macs"
  homepage "https://github.com/eswaraditya/maccheck"
  version "0.1.0"
  license "MIT"

  depends_on "python@3.12"

  def install
    bin.install "maccheck.py" => "maccheck"
  end

  test do
    system "#{bin}/maccheck"
  end
end
