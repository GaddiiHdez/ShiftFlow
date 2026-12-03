package com.shiftflow.app;

import androidx.core.content.FileProvider;

/** Only serves the updater's private cache directory to Android's package installer. */
public final class UpdateFileProvider extends FileProvider {}
