#include "basic/pregel-dev.h" // Pregel framework types and runtime helpers.
#include <algorithm>
#include <iterator>
#include <set>
#include <iostream>
#include <fstream>
#include <unordered_set>
using namespace std; // Allow unqualified use of std symbols.

// Make the binstreams work with long longs. That way, it won't have an overflow
// for very large graphs
inline ibinstream &operator<<(ibinstream &m, long long i)
{
	m.raw_bytes(&i, sizeof(long long));
	return m;
}

inline obinstream &operator>>(obinstream &m, long long &i)
{
	i = *(long long *)m.raw_bytes(sizeof(long long));
	return m;
}

// input line format: vertexID \t numOfNeighbors neighbor1 neighbor2 ...
// output line format: v \t triangleCount(v) ...

struct TCValue_pregel // Per-vertex state stored with the graph
{
	int triangle_count;				// Number of triangles counted for this vertex
	vector<VertexID> incomingEdges; // Incoming neighbors
	vector<VertexID> edges;			// Outgoing neighbors
};

ibinstream &operator<<(ibinstream &m, const TCValue_pregel &v) // Serialize vertex state.
{
	m << v.triangle_count; // Write triangle count.
	m << v.edges;		   // Write adjacency list.
	return m;
}

obinstream &operator>>(obinstream &m, TCValue_pregel &v) // Deserialize vertex state.
{
	m >> v.triangle_count; // Read triangle count.
	m >> v.edges;		   // Read adjacency list.
	return m;
}

//====================================

class TCVertex_pregel : public Vertex<VertexID, TCValue_pregel, vector<vector<VertexID>>> // Triangle-count vertex logic.
{
public:
	virtual void compute(MessageContainer &messages) // Execute one superstep.
	{
		if (step_num() == 1)
		{
			// On the first step, send my ID to all neighbors so they can see their incoming nodes
			for (vector<VertexID>::iterator itr = value().edges.begin(); itr != value().edges.end(); itr++)
			{
				vector<VertexID> incomingNode(1, id);
				send_message(*itr, vector<vector<VertexID>>(1, incomingNode));
			}
		}
		else if (step_num() == 2)
		{
			// On the second step, read incoming nodes and send it to all my neighbors
			for (MessageIter itr = messages.begin(); itr != messages.end(); itr++)
			{
				for (vector<vector<VertexID>>::const_iterator msgItr = itr->begin(); msgItr != itr->end(); ++msgItr)
				{
					value().incomingEdges.push_back(msgItr->front());
				}
			}

			for (vector<VertexID>::iterator itr = value().edges.begin(); itr != value().edges.end(); itr++)
			{
				send_message(*itr, vector<vector<VertexID>>(1, value().incomingEdges));
			}
		}
		else if (step_num() == 3)
		{
			// On the third step, read the neighbor lists and count the triangles
			int numTriangles = 0;
			for (MessageIter itr = messages.begin(); itr != messages.end(); itr++)
			{
				for (vector<vector<VertexID>>::const_iterator msgItr = itr->begin(); msgItr != itr->end(); ++msgItr)
				{
					const vector<VertexID> &neighborIncoming = *msgItr;

					// Get the number of intersecting nodes. Each 1 represents a triangle
					unordered_set<VertexID> intersection(neighborIncoming.begin(), neighborIncoming.end());
					for (VertexID id : value().edges)
					{
						if (intersection.count(id))
						{
							numTriangles++;
						}
					}
				}
			}

			// Same triangles counted multiple times is handled later
			value().triangle_count = numTriangles;

			vote_to_halt();
		}
		else
		{
			// Halt if the step number is anything else
			vote_to_halt();
		}
	}
};

//====================================

class TCAgg_pregel : public Aggregator<TCVertex_pregel, long long, long long> // Sum all of the triangle counts
{
private:
	long long sum;

public:
	virtual void init()
	{
		sum = 0;
	}

	virtual void stepPartial(TCVertex_pregel *v)
	{
		sum += v->value().triangle_count;
	}

	virtual void stepFinal(long long *part)
	{
		sum += *part;
	}

	virtual long long *finishPartial() { return &sum; }
	virtual long long *finishFinal()
	{
		// At this point, we will divide the total by 3 because
		// each vertex counted itself to be in the same triangle 3 times
		// sum /= 3;
		return &sum;
	}
};

class TCCombiner_pregel : public Combiner<vector<vector<VertexID>>> // Batch neighbor-list messages for the same vertex.
{
public:
	virtual void combine(vector<vector<VertexID>> &old_msg, const vector<vector<VertexID>> &new_msg)
	{
		old_msg.insert(old_msg.end(), new_msg.begin(), new_msg.end());
	}
};

class TCWorker_pregel : public Worker<TCVertex_pregel, TCAgg_pregel> // Load input and emit output lines.
{
	char buf[100]; // Scratch buffer for formatted output.
public:
	virtual TCVertex_pregel *toVertex(char *line) // Parse one graph line into a vertex.
	{
		char *pch;
		pch = strtok(line, "\t"); // Split vertex id from neighbor list.
		TCVertex_pregel *v = new TCVertex_pregel;
		v->id = atoi(pch); // Store the vertex id.
		v->value().triangle_count = 0;
		pch = strtok(NULL, " "); // Read the neighbor count.
		int num = atoi(pch);
		for (int i = 0; i < num; i++) // Read each neighbor id.
		{
			pch = strtok(NULL, " ");
			v->value().edges.push_back(atoi(pch)); // Append the outgoing edge.
		}
		return v;
	}

	virtual void toline(TCVertex_pregel *v, BufferedWriter &writer) // Write a vertex result line.
	{
		sprintf(buf, "%d\t%d\n", v->id, v->value().triangle_count); // Format id and triangle count.
		writer.write(buf);											// Emit the line to the output file.
	}
};

void pregel_trianglecount(string in_path, string out_path, bool use_combiner) // Run the triangle-count job.
{
	WorkerParams param;
	param.input_path = in_path;
	param.output_path = out_path;
	param.force_write = true;
	param.native_dispatcher = false;
	TCWorker_pregel worker;
	TCCombiner_pregel combiner;
	if (use_combiner)
	{
		worker.setCombiner(&combiner);
	}
	TCAgg_pregel agg;
	worker.setAggregator(&agg);
	worker.run(param); // Execute the Pregel computation.

	// Output the total triangle count
	if (get_worker_id() == MASTER_RANK)
	{
		long long triangleCount = *(long long *)getAgg();

		hdfsFS fs = getHdfsFS();
		string totalPath = out_path + "/TC_result";
		hdfsFile handle = getWHandle(totalPath.c_str(), fs);

		string text = to_string(triangleCount) + "\n";
		hdfsWrite(fs, handle, (void *)text.c_str(), text.size());

		hdfsCloseFile(fs, handle);
		hdfsDisconnect(fs);
	}
}

void pregel_pagerank_report(string in_path, string out_path, string report_path, bool use_combiner) // Run the job and write a report.
{
	WorkerParams param;
	param.input_path = in_path;
	param.output_path = out_path;
	param.force_write = true;
	param.native_dispatcher = false;
	TCWorker_pregel worker;
	TCCombiner_pregel combiner;
	if (use_combiner)
	{
		worker.setCombiner(&combiner);
	}
	TCAgg_pregel agg;
	worker.setAggregator(&agg);
	worker.run_report(param, report_path); // Execute and emit the per-worker report.
}
