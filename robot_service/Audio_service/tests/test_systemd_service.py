"""Unit tests for Audio Service systemd unit and setup_alsa installer."""

import configparser
import os
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.dirname(TEST_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

import setup_alsa


class TestSystemdUnitFile(unittest.TestCase):
    """Validate systemd unit file contents against deployment requirements."""

    @classmethod
    def setUpClass(cls):
        cls.service_file = os.path.join(
            SERVICE_DIR,
            "audio-service.service",
        )

    def test_service_file_exists(self):
        self.assertTrue(
            os.path.isfile(self.service_file),
            f"Service file not found at {self.service_file}",
        )

    def test_service_configuration_contract(self):
        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        read_files = config.read(self.service_file, encoding="utf-8")
        self.assertEqual(read_files, [self.service_file])

        # Section: Unit
        self.assertTrue(config.has_section("Unit"))
        after_deps = config.get("Unit", "After").split()
        self.assertIn("sound.target", after_deps)
        self.assertIn("alsa-mic-init.service", after_deps)
        self.assertIn("mosquitto.service", after_deps)

        req_deps = config.get("Unit", "Requires").split()
        self.assertIn("alsa-mic-init.service", req_deps)
        self.assertIn("mosquitto.service", req_deps)

        self.assertTrue(config.has_option("Unit", "StartLimitIntervalSec"))
        self.assertTrue(config.has_option("Unit", "StartLimitBurst"))

        # Section: Service
        self.assertTrue(config.has_section("Service"))
        self.assertEqual(config.get("Service", "Type"), "simple")
        self.assertEqual(config.get("Service", "User"), "pi5")
        self.assertEqual(
            config.get("Service", "WorkingDirectory"),
            "/home/pi5/Audio_service",
        )
        self.assertEqual(
            config.get("Service", "ExecStart"),
            "/usr/bin/python3 /home/pi5/Audio_service/main.py",
        )
        self.assertEqual(config.get("Service", "Restart"), "on-failure")
        self.assertTrue(config.has_option("Service", "RestartSec"))
        self.assertIn("PYTHONUNBUFFERED=1", config.get("Service", "Environment"))

        # Section: Install
        self.assertTrue(config.has_section("Install"))
        self.assertEqual(config.get("Install", "WantedBy"), "multi-user.target")

    def test_loopback_test_not_enabled_by_default_in_service(self):
        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        config.read(self.service_file, encoding="utf-8")
        env = config.get("Service", "Environment")
        self.assertNotIn("ADAM_AUDIO_LOOPBACK_TEST=1", env)
        self.assertNotIn("ADAM_AUDIO_LOOPBACK_TEST", env)


class TestAlsaSymbolicCardConfig(unittest.TestCase):
    """Regression: ALSA config files must use symbolic card ID, not numeric index."""

    SYMBOLIC_CARD = "sndrpigooglevoi"

    def _read(self, name):
        path = os.path.join(SERVICE_DIR, name)
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_asound_conf_uses_symbolic_card(self):
        content = self._read("asound.conf")
        # Quoted card value is the desired convention here. On the Pi test,
        # the failure came from a temporary .asoundrc merging a numeric card
        # from old /etc; with the ALSA pcm.! override in place, an unquoted
        # symbolic ID also parsed fine, so quoting is not strictly required.
        self.assertIn(f'card "{self.SYMBOLIC_CARD}"', content)
        self.assertNotIn(f"card {self.SYMBOLIC_CARD}", content)
        self.assertNotIn("card 2", content)

    def test_asound_conf_preserves_mic_boost_range(self):
        content = self._read("asound.conf")
        self.assertIn('name "Mic Boost"', content)
        self.assertIn("min_dB -5.0", content)
        self.assertIn("max_dB 12.0", content)

    def test_alsa_mic_init_service_uses_symbolic_card(self):
        content = self._read("alsa-mic-init.service")
        self.assertIn(f"amixer -c {self.SYMBOLIC_CARD} sset 'Mic Boost' 10dB", content)
        self.assertNotIn("amixer -c 2", content)

    def test_setup_alsa_uses_symbolic_card(self):
        content = self._read("setup_alsa.py")
        self.assertIn(f'"{self.SYMBOLIC_CARD}"', content)
        self.assertNotIn('"amixer", "-c", "2"', content)

    def test_config_output_device_uses_symbolic_card(self):
        import config
        self.assertEqual(
            config.ALSA_OUTPUT_DEVICE,
            f"plughw:CARD={self.SYMBOLIC_CARD},DEV=0",
        )


class TestSyncToPi5Script(unittest.TestCase):
    """Regression: sync script must use mDNS + pinned repo host key, no fixed IP."""

    def _read_sync_script(self):
        path = os.path.join(SERVICE_DIR, "sync_to_pi5.ps1")
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_sync_script_uses_mdns_and_pinned_repo_host_key(self):
        content = self._read_sync_script()
        # Khong con IP co dinh cua Pi.
        self.assertNotIn("192.168.1.144", content)
        # Dung mDNS hostname.
        self.assertIn("pi5.local", content)
        # Pin host key qua alias rieng va repo .ssh_known_hosts.
        self.assertIn("HostKeyAlias=robot-pi5", content)
        self.assertIn("StrictHostKeyChecking=yes", content)
        self.assertIn(".ssh_known_hosts", content)
        self.assertIn("$PSScriptRoot", content)

    def test_config_preserves_fixed_gain_and_format(self):
        import config
        self.assertEqual(config.MIC_GAIN, 2.5)
        self.assertEqual(config.HW_SAMPLE_RATE, 16000)
        self.assertEqual(config.HW_CHANNELS, 1)
        self.assertEqual(config.SAMPLE_RATE, 16000)
        self.assertEqual(config.CHANNELS, 1)

    def test_config_loopback_defaults_preserve_production(self):
        import config
        self.assertFalse(config.ENABLE_LOOPBACK_TEST)
        self.assertEqual(config.SILENCE_THRESHOLD, 130)
        self.assertEqual(config.VAD_NOISE_MULTIPLIER, 1.65)
        self.assertEqual(config.VAD_NOISE_MARGIN, 40)
        self.assertEqual(config.VAD_SPEECH_START_CHUNKS, 3)
        self.assertEqual(config.LOOPBACK_SILENCE_THRESHOLD, 40)
        self.assertEqual(config.LOOPBACK_VAD_NOISE_MULTIPLIER, 1.2)
        self.assertEqual(config.LOOPBACK_VAD_NOISE_MARGIN, 10.0)


class TestSetupAlsaInstaller(unittest.TestCase):
    """Test setup_alsa installer behavior under root, non-root and failure conditions."""

    @patch("setup_alsa.subprocess.run")
    @patch("setup_alsa.is_root", return_value=True)
    def test_stop_conflicting_services_root(self, mock_is_root, mock_subproc):
        setup_alsa.stop_conflicting_services()
        mock_subproc.assert_called_once_with(["systemctl", "stop", "audio-service.service"], check=False)

    @patch("setup_alsa.subprocess.run")
    @patch("setup_alsa.is_root", return_value=False)
    def test_stop_conflicting_services_non_root(self, mock_is_root, mock_subproc):
        setup_alsa.stop_conflicting_services()
        mock_subproc.assert_not_called()

    @patch("setup_alsa.subprocess.run")
    @patch("setup_alsa.shutil.copyfile")
    @patch("setup_alsa.is_root", return_value=True)
    def test_install_system_files_success_root(self, mock_is_root, mock_copyfile, mock_subproc):
        success = setup_alsa.install_system_files()
        self.assertTrue(success)

        # Verify all three system files copied
        mock_copyfile.assert_any_call(setup_alsa.ASOUND_SOURCE, setup_alsa.SYSTEM_ASOUND)
        mock_copyfile.assert_any_call(setup_alsa.SERVICE_SOURCE, setup_alsa.SYSTEM_SERVICE)
        mock_copyfile.assert_any_call(setup_alsa.AUDIO_SERVICE_SOURCE, setup_alsa.SYSTEM_AUDIO_SERVICE)

        # Verify systemctl commands execution order: daemon-reload -> alsa-mic-init -> audio-service (enable -> restart)
        commands = [call.args[0] for call in mock_subproc.call_args_list]
        self.assertEqual(
            commands,
            [
                ["systemctl", "daemon-reload"],
                ["systemctl", "enable", "--now", "alsa-mic-init.service"],
                ["systemctl", "enable", "--now", "audio-service.service"],
                ["systemctl", "restart", "audio-service.service"],
            ],
        )

    @patch("setup_alsa.subprocess.run")
    @patch("setup_alsa.shutil.copyfile")
    @patch("setup_alsa.is_root", return_value=False)
    def test_install_system_files_non_root(self, mock_is_root, mock_copyfile, mock_subproc):
        success = setup_alsa.install_system_files()
        self.assertFalse(success)
        mock_copyfile.assert_not_called()
        mock_subproc.assert_not_called()

    @patch("setup_alsa.shutil.copyfile")
    @patch("setup_alsa.is_root", return_value=True)
    def test_install_system_files_copy_failure(self, mock_is_root, mock_copyfile):
        mock_copyfile.side_effect = PermissionError("Permission denied")
        success = setup_alsa.install_system_files()
        self.assertFalse(success)

    @patch("setup_alsa.subprocess.run")
    @patch("setup_alsa.shutil.copyfile")
    @patch("setup_alsa.is_root", return_value=True)
    def test_install_system_files_systemctl_failure(self, mock_is_root, mock_copyfile, mock_subproc):
        mock_subproc.side_effect = subprocess.CalledProcessError(1, ["systemctl", "daemon-reload"])
        success = setup_alsa.install_system_files()
        self.assertFalse(success)

    @patch("setup_alsa.os.path.isfile")
    def test_main_missing_source_files(self, mock_isfile):
        def isfile_side_effect(path):
            if path == setup_alsa.AUDIO_SERVICE_SOURCE:
                return False
            return True

        mock_isfile.side_effect = isfile_side_effect
        with patch("sys.argv", ["setup_alsa.py"]):
            exit_code = setup_alsa.main()
        self.assertEqual(exit_code, 1)

    @patch("setup_alsa.stop_conflicting_services")
    @patch("setup_alsa.initialize_microphone", return_value=True)
    @patch("setup_alsa.install_system_files", return_value=False)
    @patch("setup_alsa.install_user_config", return_value=True)
    @patch("setup_alsa.is_root", return_value=True)
    @patch("setup_alsa.os.path.isfile", return_value=True)
    def test_main_fails_when_root_system_install_fails(
        self, mock_isfile, mock_is_root, mock_user_config, mock_sys_files, mock_init_mic, mock_stop
    ):
        with patch("sys.argv", ["setup_alsa.py"]):
            exit_code = setup_alsa.main()
        self.assertEqual(exit_code, 1)

    @patch("setup_alsa.stop_conflicting_services")
    @patch("setup_alsa.initialize_microphone", return_value=False)
    @patch("setup_alsa.install_system_files", return_value=True)
    @patch("setup_alsa.install_user_config", return_value=True)
    @patch("setup_alsa.is_root", return_value=True)
    @patch("setup_alsa.os.path.isfile", return_value=True)
    def test_main_fails_when_mic_init_fails(
        self, mock_isfile, mock_is_root, mock_user_config, mock_sys_files, mock_init_mic, mock_stop
    ):
        with patch("sys.argv", ["setup_alsa.py"]):
            exit_code = setup_alsa.main()
        self.assertEqual(exit_code, 1)

    @patch("setup_alsa.stop_conflicting_services")
    @patch("setup_alsa.initialize_microphone", return_value=True)
    @patch("setup_alsa.install_system_files", return_value=True)
    @patch("setup_alsa.install_user_config", return_value=True)
    @patch("setup_alsa.is_root", return_value=True)
    @patch("setup_alsa.os.path.isfile", return_value=True)
    def test_main_success_flow(
        self, mock_isfile, mock_is_root, mock_user_config, mock_sys_files, mock_init_mic, mock_stop
    ):
        with patch("sys.argv", ["setup_alsa.py"]):
            exit_code = setup_alsa.main()
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
