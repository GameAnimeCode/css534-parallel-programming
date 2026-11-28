import org.apache.spark.SparkConf;
import org.apache.spark.api.java.JavaRDD;
import org.apache.spark.api.java.JavaPairRDD;
import org.apache.spark.api.java.JavaSparkContext;
import org.apache.spark.api.java.function.*;
import java.util.Arrays;
import java.util.Iterator;
import java.util.LinkedList;
import java.util.List;
import java.util.Queue;
import java.util.ArrayList;
import scala.Tuple2;

public final class ShortestPath {
    public static void main(String[] args) {
	if ( args.length < 3 ) {
	    System.err.println("Usage: ShortestPath <file> <start> <end>");
            System.exit(-1);
	}

	// start Sparks and read a given input file
	String inputFile = args[0];
        SparkConf conf = new SparkConf( ).setAppName( "BFS-based Shortest Path Search" );
        JavaSparkContext jsc = new JavaSparkContext( conf );
	JavaRDD<String> lines = jsc.textFile( inputFile );

        String start = args[1];
        String end = args[2];

        // now start a timer
        long startTime = System.currentTimeMillis();
        System.err.println("Start Timer: " + startTime);

        // Read the initial dataset into network JavaPairRDD
        JavaPairRDD<String, Data> network = lines.mapToPair(s -> {
            String subs = s.substring(s.indexOf("=") + 1);
            String curr = s.substring(0, s.indexOf("="));
            String[] pairs = subs.split(";");
            List<Tuple2<String, Integer>> neighbors = new ArrayList<Tuple2<String, Integer>>();
            for (String p : pairs) {
                Tuple2<String, Integer> t = new Tuple2<String, Integer>(p.split(",")[0], Integer.parseInt(p.split(",")[1]));
                neighbors.add(t);
            }
            // Set the default distance and prev distance to MAX_VALUE for eaiser
            // computation
            String status = start.equals(curr) ? "ACTIVE" : "INACTIVE";
            Data d = new Data(neighbors, Integer.MAX_VALUE, Integer.MAX_VALUE, status);
            return new Tuple2<>(curr, d);
        });
	
        // Start while loop if there is an active vertex in the network
        while (network.filter(d -> d._2().status.equals("ACTIVE")).count() > 0) {
            JavaPairRDD<String, Data> propagatedNetwork = network.flatMapToPair(vertex -> {
                // If a vertex is “ACTIVE”, create Tuple2( neighbor, new Data( … ) ) for
                // each neighbor where Data should include a new distance to this neighbor.
                // Add each Tuple2 to a list. Don’t forget this vertex itself back to the
                // list. Return all the list items.
           	List<Tuple2<String, Data>> list = new ArrayList<>();
                if (vertex._2().status.equals("ACTIVE")) {
		    // WORK 1: Your logic here!!
		} else {
		    list.add(vertex);
		}
		return list.iterator( );
            });

            network = propagatedNetwork.reduceByKey((k1, k2) -> {
                // For each key, (i.e., each vertex), find the shortest distance and
                // update this vertex’ Data attribute.
		    int k1Distance = k1.distance;
		    int k2Distance = k2.distance;
		    List<Tuple2<String, Integer>> k1neighbors = k1.distance;
		    List<Tuple2<String, Integer>> k2neighbors = k2.distance;
		    // WORK 2: depending on k1Distance and k2Distance, choose either
		    //         k1neighbors or k2neighbors, return new Data (...);
            });

            network = network.mapValues(value -> {
                // If a vertex’ new distance is shorter than prev, activate this vertex
                // status and replace prev with the new distance.
		// WORK 3: Your logic here!!

                return new Data(value.neighbors, distance, newPrev, newStatus);
            });

	    // Just for debugging. Erase the following code for your submission.
            // network.foreach(t -> {
            // System.err.println("NEWW: Vertex:" + t._1() + " Data:" + t._2());
            // });
        }
        long endTime = System.currentTimeMillis();
        System.err.println("Stop Timer: " + endTime);
        System.err.println("Elapsed time is: " + (endTime - startTime));
        List<Tuple2<String, Data>> destList;
	destList = network.filter(t -> t._1().equals(end)).collect();
        System.err.println("from " + start + " to " + end + " takes distance = " + destList.get(0)._2().distance);	
    }
}
