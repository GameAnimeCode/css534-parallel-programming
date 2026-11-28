#include "pregel_app_trianglecount.h"

int main(int argc, char* argv[]){
	init_workers();
	// HDFS home of whoever runs the job, the /user/$USER that run.sh uses.
	string home = string("/user/") + getenv("USER");
	pregel_trianglecount(home + "/input", home + "/output", true);
	worker_finalize();
	return 0;
}
