#ifndef RUNNER_SCREEN_CONTROL_H_
#define RUNNER_SCREEN_CONTROL_H_

#include <flutter/binary_messenger.h>

// UI Automation screen control. It stays off until Dart turns it on,
// and it does not write a screen image to disk.
void PrepareWindowsDpi();
void RegisterScreenControl(flutter::BinaryMessenger* messenger);
void ShutdownScreenControl();

#endif  // RUNNER_SCREEN_CONTROL_H_
