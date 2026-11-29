/*********************************************************************
*                   (c) SEGGER Microcontroller GmbH                  *
*                        The Embedded Experts                        *
*                           www.segger.com                           *
**********************************************************************
*        SEGGER RTT * Real Time Transfer for embedded targets        *
*                  https://github.com/SEGGERMicro/RTT                *
**********************************************************************
Purpose : User configuration file for RTT (angepasst fuer NXP-Cup K64).
          Lizenz: siehe LICENSE_SEGGER_RTT.md
----------------------------------------------------------------------
*/
#ifndef SEGGER_RTT_CONF_H
#define SEGGER_RTT_CONF_H

#define RTT_USE_ASM                       0     /* nur C, keine .S-Datei noetig */
#define SEGGER_RTT_MAX_NUM_UP_BUFFERS     (1)
#define SEGGER_RTT_MAX_NUM_DOWN_BUFFERS   (1)
#define BUFFER_SIZE_UP                    (2048)
#define BUFFER_SIZE_DOWN                  (32)
#define SEGGER_RTT_MODE_DEFAULT           SEGGER_RTT_MODE_NO_BLOCK_SKIP  /* nie blockieren */

#endif
/*************************** End of file ****************************/
