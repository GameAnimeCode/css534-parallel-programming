import java.util.*;

public class GraphMap {
    public int[] neighbors = null;
    public int[] distances = null; 
    public GraphMap( int nNodes, int nodeId ) {
	
	// Prepare temporal storages for neighboring information
	ArrayList<Integer> neighborsList = new ArrayList<Integer>( );
	ArrayList<Integer> distancesList = new ArrayList<Integer>( );
	
	// All nodes have the same random number generator
	Random rand = new Random( 0 );
	// All nodes have the same upper limit
	int upperLimit = ( int )( nNodes * 0.3 );
	
	for ( int i = 0; i < nNodes; i++ ) {
	    // Generate # neighbors from node i
	    int nNeighbors = rand.nextInt( upperLimit );
	    if ( nNeighbors == 0 ) nNeighbors = 1;
	    
	    // Generate neighboring nodes from node i
	    for ( int j = 0; j < nNeighbors; j++ ) {
		int neighbor = rand.nextInt( nNodes );
		int distance = rand.nextInt( nNodes );
		if ( distance == 0 ) distance = 1;
		if ( i == nodeId ) {
		    // check if this is a self-directed link
		    if ( neighbor == nodeId )
			continue;
		    // check if this is a duplication
		    if ( neighborsList.indexOf( Integer.valueOf( neighbor ) )
			 == -1 ) {
			// store my neighbor and its distance
			neighborsList.add( Integer.valueOf( neighbor ) );
			distancesList.add( Integer.valueOf( distance ) );
		    }
		}
		else if ( neighbor == nodeId ) {
		    // check if this is a duplication
		    if ( neighborsList.indexOf( Integer.valueOf( i ) )
			 == -1 ) {
			// store my neighbor and its distance
			neighborsList.add( Integer.valueOf( i ) );
			distancesList.add( Integer.valueOf( distance ) );
		    }
		}
	    }
	}
	neighbors = new int[neighborsList.size( )];
	distances = new int[distancesList.size( )];
	for ( int i = 0; i < neighborsList.size( ); i++ ) {
	    neighbors[i] = neighborsList.get( i );
	    distances[i] = distancesList.get( i );
	}
    }
}
