LICENSE = '-------------------------------------------------------\nAbout The Cisco-Provided Binary of OpenH264 Video Codec\n-------------------------------------------------------\n\nCisco provides this program under the terms of the BSD license.  \n\nAdditionally, this binary is licensed under Cisco’s AVC/H.264 Patent Portfolio License from MPEG LA, at no cost to you, provided that the requirements and conditions shown below in the AVC/H.264 Patent Portfolio sections are met.  \n\nAs with all AVC/H.264 codecs, you may also obtain your own patent license from MPEG LA or from the individual patent owners, or proceed at your own risk.  Your rights from Cisco under the BSD license are not affected by this choice.  \n\nFor more information on the OpenH264 binary licensing, please see the OpenH264 FAQ found at http://www.openh264.org/faq.html#binary \n\nA corresponding source code to this binary program is available under the same BSD terms, which can be found at http://www.openh264.org\n\n-----------\nBSD License\n-----------\n\nCopyright © 2014 Cisco Systems, Inc.\n\nAll rights reserved.\n\nRedistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:\n\n1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.\n\n2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.\n\nTHIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS “AS IS” AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.\n\n-----------------------------------------\nAVC/H.264 Patent Portfolio License Notice\n-----------------------------------------\n\nThe binary form of this Software is distributed by Cisco under the AVC/H.264 Patent Portfolio License from MPEG LA, and is subject to the following requirements, which may or may not be applicable to your use of this software: \n\nTHIS PRODUCT IS LICENSED UNDER THE AVC PATENT PORTFOLIO LICENSE FOR THE PERSONAL USE OF A CONSUMER OR OTHER USES IN WHICH IT DOES NOT RECEIVE REMUNERATION TO (i) ENCODE VIDEO IN COMPLIANCE WITH THE AVC STANDARD (“AVC VIDEO”) AND/OR (ii) DECODE AVC VIDEO THAT WAS ENCODED BY A CONSUMER ENGAGED IN A PERSONAL ACTIVITY AND/OR WAS OBTAINED FROM A VIDEO PROVIDER LICENSED TO PROVIDE AVC VIDEO.  NO LICENSE IS GRANTED OR SHALL BE IMPLIED FOR ANY OTHER USE.  ADDITIONAL INFORMATION MAY BE OBTAINED FROM MPEG LA, L.L.C. SEE HTTP://WWW.MPEGLA.COM\n\nAccordingly, please be advised that content providers and broadcasters using AVC/H.264 in their service may be required to obtain a separate use license from MPEG LA, referred to as "(b) sublicenses" in the SUMMARY OF AVC/H.264 LICENSE TERMS from MPEG LA found at http://www.openh264.org/mpegla\n\n---------------------------------------------\nAVC/H.264 Patent Portfolio License Conditions\n---------------------------------------------\n\nIn addition, the Cisco-provided binary of this Software is licensed under Cisco\'s license from MPEG LA only if the following conditions are met:\n\n1. The Cisco-provided binary is separately downloaded to an end user’s device, and not integrated into or combined with third party software prior to being downloaded to the end user’s device;\n\n2. The end user must have the ability to control (e.g., to enable, disable, or re-enable) the use of the Cisco-provided binary;\n\n3. Third party software, in the location where end users can control the use of the Cisco-provided binary, must display the following text:\n\n       "OpenH264 Video Codec provided by Cisco Systems, Inc."\n\n4.  Any third-party software that makes use of the Cisco-provided binary must reproduce all of the above text, as well as this last condition, in the EULA and/or in another location where licensing information is to be presented to the end user.  \n \n\n\n                          v1.0\n'
import struct
import sys
from pathlib import Path
from PyQt6.QtCore import QProcess, QSize, Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QDialog, QFileDialog, QLabel, QPushButton,
                             QTextEdit, QVBoxLayout)
import openh264


def image(width, height, pixels):
    from PyQt6.QtMultimedia import QVideoFrame, QVideoFrameFormat
    fmt = QVideoFrameFormat(QSize(width, height), QVideoFrameFormat.PixelFormat.Format_YUV420P)
    frame = QVideoFrame(fmt)
    if not frame.map(QVideoFrame.MapMode.WriteOnly):
        raise ValueError("Could not allocate video frame")
    offset = 0
    try:
        for i in range(3):
            w, h = (width, height) if not i else (width//2, height//2)
            bits = frame.bits(i)
            stride = frame.bytesPerLine(i)
            bits.setsize(frame.mappedBytes(i))
            for row in range(h):
                bits[row*stride:row*stride+w] = pixels[offset:offset+w]
                offset += w
    finally:
        frame.unmap()
    return frame.toImage()


class Panel(QDialog):
    def __init__(self, parent, folder):
        super().__init__(parent)
        self.setWindowTitle("Finch · Local video")
        self.folder = Path(folder) / 'Codecs'
        self.path = self.folder / openh264.TARGET[0]
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("OpenH264 Video Codec provided by Cisco Systems, Inc."))
        layout.addWidget(QLabel("Optional Cisco download · Local MP4 video only, without audio.\n"
                                "Does not change website playback. Open only trusted files."))
        terms = QTextEdit(readOnly=True)
        terms.setPlainText(LICENSE)
        layout.addWidget(terms)
        self.screen = QLabel()
        self.screen.setFixedSize(480, 270)
        self.screen.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.screen)
        self.status = QLabel()
        layout.addWidget(self.status)
        self.controls = []
        for title, fn in [('Download and enable', self.toggle), ('Play sample', lambda: self.start('')),
                          ('Open local MP4…', self.choose), ('Stop', self.stop)]:
            button = QPushButton(title)
            button.clicked.connect(fn)
            layout.addWidget(button)
            self.controls.append(button)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(lambda: self.proc.write(b'+'))
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.receive)
        self.proc.finished.connect(self.complete)
        self.proc.errorOccurred.connect(self.error)
        self.finished.connect(self.stop)
        self.reset()

    def reset(self):
        enabled = self.path.is_file()
        self.controls[0].setText('Disable and remove OpenH264' if enabled else 'Download and enable OpenH264 2.7.0')
        for button, state in zip(self.controls, [True, enabled, enabled, False]):
            button.setEnabled(state)

    def toggle(self):
        if self.path.is_file():
            try:
                self.path.unlink()
                self.status.setText('Disabled')
                self.screen.clear()
            except OSError:
                self.status.setText('Could not remove codec. Close other players and retry.')
            self.reset()
        else:
            self.start(None)

    def choose(self):
        name, _ = QFileDialog.getOpenFileName(self, 'Trusted MP4 · up to 256 MiB', '', 'Video (*.mp4)')
        if name and '\n' not in name:
            self.start(name)

    def start(self, name):
        self.installing = name is None
        self.stopped = False
        self.count = 0
        self.buffer = bytearray()
        self.screen.clear()
        self.status.setText('Downloading from Cisco…' if self.installing else 'Opening video…')
        for button in self.controls:
            button.setEnabled(button == self.controls[-1])
        args = [] if getattr(sys, 'frozen', False) else ['-I', '-B', '-c',
            'import sys;sys.path.insert(0,sys.argv.pop(1));import openh264;openh264.helper(*sys.argv[1:])',
            str(Path(__file__).resolve().parent)]
        args.extend(['--install-codec' if self.installing else '--play-codec', str(self.folder.resolve())])
        exe = Path(sys.executable)
        if sys.platform == 'win32' and exe.name.lower() == 'finch.exe' and not getattr(sys, 'frozen', False):
            exe = exe.parent / 'runtime' / 'python.exe'
        elif exe.name.lower() == 'pythonw.exe':
            exe = exe.with_name('python.exe')
        self.proc.start(str(exe), args)
        if not self.installing:
            self.proc.write((name+'\n').encode())

    def receive(self):
        self.buffer.extend(self.proc.readAllStandardOutput().data())
        if len(self.buffer) < 12:
            return
        w, h, delay = struct.unpack_from('>III', self.buffer)
        if not (0 < w <= 1920 and 0 < h <= 1080 and 10 <= delay <= 1000):
            self.stop()
            return
        if len(self.buffer) < 12+w*h*3//2:
            return
        try:
            pic = image(w, h, bytes(self.buffer[12:]))
            if pic.isNull():
                raise ValueError()
            self.screen.setPixmap(QPixmap.fromImage(pic).scaled(
                self.screen.size(), Qt.AspectRatioMode.KeepAspectRatio))
        except (ValueError, ImportError, RuntimeError):
            self.stop()
            self.status.setText('Could not display video on this system.')
            return
        self.buffer.clear()
        self.count += 1
        self.status.setText(f'OpenH264 · {w} × {h} · Frame {self.count}')
        self.timer.start(delay)

    def stop(self):
        self.timer.stop()
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.stopped = True
            self.proc.kill()
            self.proc.waitForFinished(1500)

    def error(self, reason):
        if reason == QProcess.ProcessError.FailedToStart:
            self.status.setText('Could not start the codec helper.')
            self.reset()

    def complete(self, code, exit_status):
        self.timer.stop()
        if self.stopped:
            message = 'Stopped'
        elif self.installing:
            message = 'Download or verification failed.' if code else 'Verified and enabled'
        elif code or not self.count:
            message = 'Playback failed. Check the MP4 format or reinstall the codec.'
        else:
            message = f'OpenH264 · Finished · {self.count} frames'
        self.status.setText(message)
        self.reset()
