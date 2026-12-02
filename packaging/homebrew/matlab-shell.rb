class MatlabShell < Formula
  desc "Interactive terminal MATLAB workspace (TUI)"
  homepage "https://github.com/muzijin701/matlab-shell"
  version "0.2.1"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/muzijin701/matlab-shell/releases/download/v0.2.1/matlab-shell-0.2.1-macos-arm64.tar.gz"
      sha256 "cd25b99fd42d8de17e0d802a45346cc94873cccb76c09b1a186747562b082110"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/muzijin701/matlab-shell/releases/download/v0.2.1/matlab-shell-0.2.1-linux-x86_64.tar.gz"
      sha256 "27615223b3507300bffde2d745668e69eb2f0b2262600c5aef0a1f4ba6059c65"
    end
  end

  def install
    rm_rf "data"
    libexec.install Dir["*"]
    bin.install_symlink libexec/"msh"
    bin.install_symlink libexec/"matlab-shell"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/msh --version")
  end
end
