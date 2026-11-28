#include "basic/pregel-dev.h"
using namespace std;


const int INF = 1000000000;
const VertexID BFS_SOURCE = 2;
const int BFS_ROUND = 100;

struct BFSValue_pregel
{
        int dist;
        vector<VertexID> edges;
};

ibinstream & operator<<(ibinstream & m, const BFSValue_pregel & v)
{
        m << v.dist;
        m << v.edges;
        return m;
}

obinstream & operator>>(obinstream & m, BFSValue_pregel & v)
{
        m >> v.dist;
        m >> v.edges;
        return m;
}

class BFSVertex_pregel:
        public Vertex<VertexID, BFSValue_pregel, int>
{
        public:
                void broadcast(int msg)
                {
                        vector<VertexID> & nbs = value().edges;

                        for(int i = 0; i < nbs.size(); i++)
                        {
                                send_message(nbs[i], msg);
                        }
                }

                virtual void compute(MessageContainer & messages)
                {
                        if(step_num() == 1)
                        {
                                if(id == BFS_SOURCE)
                                {
                                        value().dist = 0;
                                        broadcast(1);
                                }
                        }
                        else
                        {
                                int min_msg = INF;

                                for(int i = 0; i < messages.size(); i++)
                                {
                                        if(messages[i] < min_msg)
                                        {
                                                min_msg = messages[i];
                                        }
                                }

                                if(min_msg < value().dist)
                                {
                                        value().dist = min_msg;

                                        if(step_num() < BFS_ROUND)
                                        {
                                                broadcast(min_msg + 1);
                                        }
                                }
                        }

                        if(step_num() >= BFS_ROUND)
                        {
                                vote_to_halt();
                        }
                }
};

class BFSWorker_pregel:
        public Worker<BFSVertex_pregel>
{
        char buf[100];

        public:
                virtual BFSVertex_pregel* toVertex(char* line)
                {
                        char* pch;

                        pch = strtok(line, "\t");

                        BFSVertex_pregel* v = new BFSVertex_pregel;
                        v->id = atoi(pch);
                        v->value().dist = INF;

                        pch = strtok(NULL, " ");
                        int num = atoi(pch);

                        for(int i = 0; i < num; i++)
                        {
                                pch = strtok(NULL, " ");
                                v->value().edges.push_back(atoi(pch));
                        }

                        return v;
                }

                virtual void toline(
                        BFSVertex_pregel* v,
                        BufferedWriter& writer)
                {
                        int output_dist = v->value().dist;

                        if(output_dist == INF)
                        {
                                output_dist = -1;
                        }

                        sprintf(buf, "%d\t%d\n", v->id, output_dist);
                        writer.write(buf);
                }
};

class BFSCombiner_pregel:
        public Combiner<int>
{
        public:
                virtual void combine(
                        int& old,
                        const int& new_msg)
                {
                        if(old > new_msg)
                        {
                                old = new_msg;
                        }
                }
};

void pregel_bfs(
        string in_path,
        string out_path,
        bool use_combiner)
{
        WorkerParams param;
        param.input_path = in_path;
        param.output_path = out_path;
        param.force_write = true;
        param.native_dispatcher = false;

        BFSWorker_pregel worker;
        BFSCombiner_pregel combiner;

        if(use_combiner)
        {
                worker.setCombiner(&combiner);
        }

        worker.run(param);
}
