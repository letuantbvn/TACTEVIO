// Test SDK ABI against a real built DLL; no game process is needed.
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include "scssdk_telemetry.h"
#include "common/scssdk_telemetry_truck_common_channels.h"
static scs_telemetry_event_callback_t ev[3];static scs_context_t ec[3];
static scs_telemetry_channel_callback_t cb[4];static scs_context_t cc[4];
static const char* ch[]={SCS_TELEMETRY_TRUCK_CHANNEL_speed,SCS_TELEMETRY_TRUCK_CHANNEL_engine_rpm,SCS_TELEMETRY_TRUCK_CHANNEL_fuel,SCS_TELEMETRY_TRUCK_CHANNEL_engine_gear};
static const scs_event_t et[]={SCS_TELEMETRY_EVENT_frame_end,SCS_TELEMETRY_EVENT_started,SCS_TELEMETRY_EVENT_paused};
static SCSAPI_RESULT reg_event(scs_event_t e,scs_telemetry_event_callback_t callback,scs_context_t ctx){for(int i=0;i<3;i++)if(e==et[i]){ev[i]=callback;ec[i]=ctx;return SCS_RESULT_ok;}return SCS_RESULT_not_found;}
static SCSAPI_RESULT reg_channel(scs_string_t name,scs_u32_t index,scs_value_type_t type,scs_u32_t flags,scs_telemetry_channel_callback_t callback,scs_context_t ctx){for(int i=0;i<4;i++)if(!strcmp(name,ch[i])){cb[i]=callback;cc[i]=ctx;return SCS_RESULT_ok;}return SCS_RESULT_not_found;}
static SCSAPI_VOID logfn(scs_log_type_t t,scs_string_t s){}
int main(int argc,char**argv){
 if(argc!=3)return 1;HMODULE lib=LoadLibraryA(argv[1]);if(!lib)return 2;
 auto init=reinterpret_cast<decltype(&scs_telemetry_init)>(GetProcAddress(lib,"scs_telemetry_init"));
 auto shutdown=(void(*)())GetProcAddress(lib,"scs_telemetry_shutdown");
 if(!init||!shutdown)return 3;
 scs_telemetry_init_params_v101_t p={};p.common.game_id=argv[2];p.common.game_name="Fixture";p.common.log=logfn;p.register_for_event=reg_event;p.register_for_channel=reg_channel;
 if(init(SCS_TELEMETRY_VERSION_1_01,&p)!=SCS_RESULT_ok)return 4;
 for(int i=0;i<3;i++)if(!ev[i])return 5;for(int i=0;i<4;i++)if(!cb[i])return 6;
 ev[1](et[1],nullptr,ec[1]);scs_value_t v={};
 for(int i=0;i<4;i++){v.type=i==3?SCS_VALUE_TYPE_s32:SCS_VALUE_TYPE_float;if(i==3)v.value_s32.value=8;else v.value_float.value=i==0?25:i==1?1600:120;cb[i](ch[i],SCS_U32_NIL,&v,cc[i]);}
 Sleep(250);ev[0](et[0],nullptr,ec[0]);wchar_t path[MAX_PATH];GetEnvironmentVariableW(L"LOCALAPPDATA",path,MAX_PATH);wcscat(path,L"\\StreamDeskTelemetry\\truck.json");
 FILE* f=_wfopen(path,L"rb");if(!f)return 7;char buf[512]={};fread(buf,1,sizeof(buf)-1,f);fclose(f);puts(buf);
 if(!strstr(buf,"\"speed_mps\":25.00")||!strstr(buf,"\"rpm\":1600")||!strstr(buf,"\"fuel_l\":120.00")||!strstr(buf,"\"gear\":8"))return 8;
 ev[2](et[2],nullptr,ec[2]);shutdown();FreeLibrary(lib);return 0;
}
