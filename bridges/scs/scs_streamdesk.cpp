// TACTEVIO read-only SCS Telemetry SDK 1.14 plugin (Windows x64).
#include <windows.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "scssdk_telemetry.h"
#include "common/scssdk_telemetry_truck_common_channels.h"
#include "eurotrucks2/scssdk_eut2.h"
#include "amtrucks/scssdk_ats.h"
static wchar_t output[MAX_PATH],tmp[MAX_PATH];
static const char *game="ets2";
static float speed,rpm,fuel;
static int gear,valid[4],paused=1,active=0;
static ULONGLONG last=0;
static void publish(int force){
    ULONGLONG now=GetTickCount64();
    if(!force && now-last<200)return;last=now;
    if(!output[0])return;
    char data[512],s[48]="null",r[48]="null",f[48]="null",g[48]="null";
    if(valid[0]&&isfinite(speed)&&fabsf(speed)<150){int n=(int)roundf(fabsf(speed)*100);snprintf(s,sizeof(s),"%s%d.%02d",speed<0?"-":"",n/100,n%100);}
    if(valid[1]&&isfinite(rpm)&&rpm>=0&&rpm<=20000)snprintf(r,sizeof(r),"%d",(int)roundf(rpm));
    if(valid[2]&&isfinite(fuel)&&fuel>=0&&fuel<=3000){int n=(int)roundf(fuel*100);snprintf(f,sizeof(f),"%d.%02d",n/100,n%100);}
    if(valid[3]&&gear>=-20&&gear<=40)snprintf(g,sizeof(g),"%d",gear);
    int n=snprintf(data,sizeof(data),"{\"schema\":1,\"game\":\"%s\",\"active\":%s,\"paused\":%s,\"speed_mps\":%s,\"rpm\":%s,\"fuel_l\":%s,\"gear\":%s}",game,active?"true":"false",paused?"true":"false",s,r,f,g);
    if(n<=0||n>=sizeof(data))return;
    HANDLE h=CreateFileW(tmp,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(h==INVALID_HANDLE_VALUE)return;
    DWORD written=0;BOOL ok=WriteFile(h,data,(DWORD)n,&written,NULL);CloseHandle(h);
    if(ok&&written==(DWORD)n)MoveFileExW(tmp,output,MOVEFILE_REPLACE_EXISTING);
    else DeleteFileW(tmp);
}
static SCSAPI_VOID store(const scs_string_t name,const scs_u32_t index,const scs_value_t *const value,const scs_context_t context){
    int i=(int)(intptr_t)context;
    if(i<0||i>3)return;
    valid[i]=0;if(!value)return;
    if(i==3&&value->type==SCS_VALUE_TYPE_s32){gear=value->value_s32.value;valid[i]=1;}
    else if(i<3&&value->type==SCS_VALUE_TYPE_float){float v=value->value_float.value;if(i==0)speed=v;else if(i==1)rpm=v;else fuel=v;valid[i]=1;}
}
static SCSAPI_VOID event(const scs_event_t type,const void *const info,const scs_context_t context){
    if(type==SCS_TELEMETRY_EVENT_paused){paused=1;publish(1);}
    else if(type==SCS_TELEMETRY_EVENT_started){paused=0;publish(1);}
    else if(type==SCS_TELEMETRY_EVENT_frame_end)publish(0);
}
__declspec(dllexport) SCSAPI_RESULT scs_telemetry_init(const scs_u32_t version,const scs_telemetry_init_params_t *const params){
    if(version!=SCS_TELEMETRY_VERSION_1_01||!params)return SCS_RESULT_unsupported;
    const scs_telemetry_init_params_v101_t *p=(const scs_telemetry_init_params_v101_t*)params;
    if(!strcmp(p->common.game_id,SCS_GAME_ID_EUT2))game="ets2";
    else if(!strcmp(p->common.game_id,SCS_GAME_ID_ATS))game="ats";
    else return SCS_RESULT_unsupported;
    wchar_t dir[MAX_PATH];DWORD n=GetEnvironmentVariableW(L"LOCALAPPDATA",dir,MAX_PATH);
    if(!n||n>=MAX_PATH-64)return SCS_RESULT_generic_error;
    wcscat(dir,L"\\StreamDeskTelemetry");CreateDirectoryW(dir,NULL);
    swprintf(output,MAX_PATH,L"%ls\\truck.json",dir);swprintf(tmp,MAX_PATH,L"%ls\\truck_%lu.tmp",dir,(unsigned long)GetCurrentProcessId());
    if(p->register_for_event(SCS_TELEMETRY_EVENT_frame_end,event,NULL)!=SCS_RESULT_ok||
       p->register_for_event(SCS_TELEMETRY_EVENT_paused,event,NULL)!=SCS_RESULT_ok||
       p->register_for_event(SCS_TELEMETRY_EVENT_started,event,NULL)!=SCS_RESULT_ok)return SCS_RESULT_generic_error;
    const char *channels[]={SCS_TELEMETRY_TRUCK_CHANNEL_speed,SCS_TELEMETRY_TRUCK_CHANNEL_engine_rpm,SCS_TELEMETRY_TRUCK_CHANNEL_fuel,SCS_TELEMETRY_TRUCK_CHANNEL_engine_gear};
    for(int i=0;i<4;i++)p->register_for_channel(channels[i],SCS_U32_NIL,i==3?SCS_VALUE_TYPE_s32:SCS_VALUE_TYPE_float,SCS_TELEMETRY_CHANNEL_FLAG_no_value,store,(scs_context_t)(intptr_t)i);
    memset(valid,0,sizeof(valid));active=1;paused=1;publish(1);return SCS_RESULT_ok;
}
__declspec(dllexport) SCSAPI_VOID scs_telemetry_shutdown(void){active=0;publish(1);DeleteFileW(tmp);}
