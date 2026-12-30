/* Loaded into a hosting game by fixed_dice.py. The game seeds its dice from the clock, /dev/urandom and what `free -m` says of the computer's
   memory. Here all of them, and `lscpu`, give answers that depend on the number DICE alone. For measuring only. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include <sys/mman.h>
static unsigned dice(void){ char *s=getenv("DICE"); return s?(unsigned)strtoul(s,0,10):1; }
static long ticks;                      /* time goes on by a millisecond with every look at it */
static long now(void){ return __sync_add_and_fetch(&ticks,1); }
int gettimeofday(struct timeval *restrict t, void *restrict z){ long n=now(); t->tv_sec=1700000000+dice()%1000000+n/1000; t->tv_usec=(n%1000)*1000; return 0; }
time_t time(time_t *p){ time_t t=1700000000+dice()%1000000; if(p)*p=t; return t; }
static int bytes(void){ unsigned char b[65536]; unsigned x=dice()*2654435761u+1; for(unsigned i=0;i<sizeof b;i++){ x^=x<<13; x^=x>>17; x^=x<<5; b[i]=x>>8; }
  int fd=memfd_create("dice",0); if(write(fd,b,sizeof b)<0) return -1; lseek(fd,0,SEEK_SET); return fd; }
static int random_file(const char *p){ return p&&(!strcmp(p,"/dev/urandom")||!strcmp(p,"/dev/random")); }
int open(const char *p,int f,...){ static int(*real)(const char*,int,...); if(!real) real=dlsym(RTLD_NEXT,"open"); va_list a; va_start(a,f); int m=va_arg(a,int); va_end(a); return random_file(p)?bytes():real(p,f,m); }
FILE *fopen(const char *p,const char *m){ static FILE*(*real)(const char*,const char*); if(!real) real=dlsym(RTLD_NEXT,"fopen"); return random_file(p)?fdopen(bytes(),"r"):real(p,m); }
FILE *popen(const char *c,const char *m){ static FILE*(*real)(const char*,const char*); if(!real) real=dlsym(RTLD_NEXT,"popen");
  if(!strcmp(c,"lscpu")) return real("printf 'CPU(s): 8\\nThread(s) per core: 2\\n'",m);
  if(strncmp(c,"free ",5)) return real(c,m);
  const char *said="printf '               total        used        free      shared  buff/cache   available\\nMem:           32000       16000        8000         500        8000       16000\\nSwap:           8000           0        8000\\nTotal:         40000       16000       16000\\n'";
  if(strstr(c,"grep Total")) said="printf 'Total:         40000       16000       16000\\n'";
  return real(said,m); }
