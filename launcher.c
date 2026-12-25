#include <string.h>
extern int _NSGetExecutablePath(char*,unsigned int*);
extern char *realpath(const char*,char*);
extern char *strrchr(const char*,int);
extern int snprintf(char*,unsigned long,const char*,...);
extern int execv(const char*,char *const*);
extern int setenv(const char*,const char*,int);
extern int chdir(const char*);
int main(int argc,char**argv){
 char raw[4096],dir[4096],bin[4096],app[4096];
 unsigned int n=sizeof raw;
 if(_NSGetExecutablePath(raw,&n)||!realpath(raw,dir))return 71;
 char *end=strrchr(dir,'/');if(!end)return 72;*end=0;
 if(snprintf(bin,sizeof bin,"%s/../Resources/python/bin/python3",dir)>=4096||snprintf(app,sizeof app,"%s/../Resources/editor/app.py",dir)>=4096)return 73;
 if(argc>2040)return 74;
 char *args[2048]={bin,"-I","-B",app};
 for(int i=1;i<argc;i++)args[3+i]=argv[i];
 setenv("PYTHONDONTWRITEBYTECODE","1",1);
 if(argc<2 || strcmp(argv[1],"--self-test")!=0)chdir("/");
 execv(bin,args);
 return 75;
}
