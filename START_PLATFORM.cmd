@echo off
rem Thin wrapper: runs projects\integrated-market-platform\START_PLATFORM.cmd.
rem Verified only on the author's workstation so far; see docs\getting-started\INSTALL_AND_RUN.md.
call "%~dp0projects\integrated-market-platform\START_PLATFORM.cmd" %*
exit /b %ERRORLEVEL%
